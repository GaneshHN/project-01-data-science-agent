#!/usr/bin/env python3
"""Budget-guarded BigQuery SQL runner, preflight checker, and BQML quality gate.

Zero external dependencies (Python standard library only). Designed to protect
careful cloud budgets when working with Project 1 (AuraRetail) or custom BigQuery
ML workflows.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BYTES_PER_MB = 1024 * 1024
BYTES_PER_TIB = 1024**4

PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9.:-]{2,62}[a-z0-9]$")
DATASET_RE = re.compile(r"^[A-Za-z0-9_]{1,1024}$")
REGION_VIEW_RE = re.compile(r"^region-[a-z0-9-]+$")
PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def load_env_file(env_path: Path) -> dict[str, str]:
    """Parse simple `export KEY=\"VALUE\"` or `KEY=VALUE` lines from a .env file."""
    env_vars: dict[str, str] = {}
    if not env_path.exists():
        return env_vars
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            env_vars[key] = val
    return env_vars


def validate_identifiers(project_id: str, dataset: str) -> None:
    """Reject empty, placeholder, or unsafe BigQuery project/dataset identifiers."""
    if not project_id or project_id in {"YOUR_PROJECT_ID", "your-gcp-project-id"}:
        raise ValueError("PROJECT_ID is unset or still uses a placeholder value.")
    if not PROJECT_ID_RE.match(project_id):
        raise ValueError(f"Invalid GCP PROJECT_ID format: {project_id!r}")
    if not DATASET_RE.match(dataset):
        raise ValueError(f"Invalid BigQuery dataset format: {dataset!r}")


def render_sql_template(sql_text: str, project_id: str, dataset: str) -> str:
    """Substitute {{PROJECT_ID}} and {{BQ_DATASET}} and verify no placeholders remain."""
    validate_identifiers(project_id, dataset)
    rendered = sql_text.replace("{{PROJECT_ID}}", project_id).replace("{{BQ_DATASET}}", dataset)
    leftover = PLACEHOLDER_RE.findall(rendered)
    if leftover:
        raise ValueError(f"Unresolved SQL placeholders remain: {sorted(set(leftover))}")
    return rendered


def split_sql_statements(sql_text: str) -> list[str]:
    """Split a GoogleSQL script into non-empty statements respecting quotes & line comments."""
    statements: list[str] = []
    current: list[str] = []
    in_single = False
    in_double = False
    in_backtick = False
    i = 0
    length = len(sql_text)

    while i < length:
        ch = sql_text[i]
        nxt = sql_text[i + 1] if i + 1 < length else ""

        if not (in_single or in_double or in_backtick):
            if ch == "-" and nxt == "-":
                newline = sql_text.find("\n", i)
                if newline == -1:
                    break
                i = newline + 1
                continue
            if ch == ";":
                stmt = "".join(current).strip()
                if stmt:
                    statements.append(stmt)
                current = []
                i += 1
                continue

        if ch == "'" and not (in_double or in_backtick):
            in_single = not in_single
        elif ch == '"' and not (in_single or in_backtick):
            in_double = not in_double
        elif ch == "`" and not (in_single or in_double):
            in_backtick = not in_backtick

        current.append(ch)
        i += 1

    trailing = "".join(current).strip()
    if trailing:
        statements.append(trailing)
    return statements


def estimate_cost_usd(total_bytes: int, price_per_tib_usd: float = 6.25) -> float:
    """Estimate on-demand BigQuery scan cost in USD from processed bytes."""
    return round((max(0, total_bytes) / BYTES_PER_TIB) * price_per_tib_usd, 6)


def extract_json_value(raw: str, opener: str) -> dict | list:
    """Extract the first valid JSON object or array from noisy CLI output."""
    decoder = json.JSONDecoder()
    expected_type = dict if opener == "{" else list
    idx = 0
    while True:
        pos = raw.find(opener, idx)
        if pos == -1:
            raise ValueError(f"No valid JSON payload starting with {opener!r} found: {raw.strip()[:300]!r}")
        try:
            obj, _ = decoder.raw_decode(raw, pos)
            if isinstance(obj, expected_type):
                return obj
        except json.JSONDecodeError:
            pass
        idx = pos + 1


def dry_run_statement(sql: str, project_id: str, bq_bin: str = "bq") -> dict:
    """Run `bq query --dry_run --format=json` and return normalized byte/cost metadata."""
    cmd = [
        bq_bin,
        f"--project_id={project_id}",
        "query",
        "--use_legacy_sql=false",
        "--dry_run",
        "--format=json",
    ]
    res = subprocess.run(cmd, input=sql, capture_output=True, text=True)
    combined = (res.stdout + "\n" + res.stderr).strip()

    if res.returncode != 0:
        if "Not found: Model" in combined or ("MODEL" in sql.upper() and "Not found" in combined):
            return {
                "status": "SKIPPED_MODEL_PENDING",
                "total_bytes": 0,
                "estimated_mb": 0.0,
                "estimated_usd": 0.0,
                "detail": "Downstream ML.* query references a model created by an earlier statement.",
            }
        raise RuntimeError(f"BigQuery dry-run failed (exit {res.returncode}): {combined}")

    # `bq` may print warnings or bracketed status text before the JSON payload.
    try:
        payload = extract_json_value(res.stdout, "{")
    except ValueError as exc:
        raise RuntimeError(f"Unexpected non-JSON dry-run output: {combined}") from exc
    stats = payload.get("statistics", {})
    total_bytes = int(stats.get("totalBytesProcessed", 0))
    return {
        "status": "OK",
        "total_bytes": total_bytes,
        "estimated_mb": round(total_bytes / BYTES_PER_MB, 3),
        "estimated_usd": estimate_cost_usd(total_bytes),
        "detail": "Dry-run succeeded",
    }


def execute_statement(
    sql: str,
    project_id: str,
    bq_bin: str = "bq",
    output_format: str = "prettyjson",
) -> str:
    """Execute a validated SQL statement via `bq query`."""
    cmd = [
        bq_bin,
        "--quiet",
        f"--project_id={project_id}",
        "query",
        "--use_legacy_sql=false",
        f"--format={output_format}",
    ]
    res = subprocess.run(cmd, input=sql, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"BigQuery execution failed (exit {res.returncode}): {res.stdout}\n{res.stderr}")
    return res.stdout


def evaluate_churn_gate(
    eval_rows: list[dict],
    min_roc_auc: float = 0.70,
    min_f1: float = 0.45,
) -> tuple[bool, str]:
    """Validate ML.EVALUATE output rows against minimum ROC-AUC and F1 thresholds."""
    if not eval_rows:
        return False, "No ML.EVALUATE rows provided."
    row = eval_rows[0]
    try:
        roc_auc = float(row["roc_auc"])
        f1_score = float(row["f1_score"])
    except (KeyError, TypeError, ValueError) as exc:
        return False, f"Missing or non-numeric roc_auc/f1_score in ML.EVALUATE payload: {exc}"

    failures = []
    if roc_auc < min_roc_auc:
        failures.append(f"roc_auc={roc_auc:.4f} < {min_roc_auc:.4f}")
    if f1_score < min_f1:
        failures.append(f"f1_score={f1_score:.4f} < {min_f1:.4f}")

    if failures:
        return False, "QUALITY GATE FAILED: " + "; ".join(failures)
    return True, f"QUALITY GATE PASSED: roc_auc={roc_auc:.4f}, f1_score={f1_score:.4f}"


def run_preflight(root: Path = ROOT) -> int:
    """Run zero-cost local hygiene checks across scripts, notebooks, and validation tests."""
    failures: list[str] = []

    for script in sorted((root / "infra").glob("*.sh")):
        raw = script.read_bytes()
        if b"\r\n" in raw:
            failures.append(f"CRLF line endings detected in {script.relative_to(root)}")

    iam_script = root / "infra" / "01_enable_apis_and_iam.sh"
    if iam_script.exists() and "--condition=None" not in iam_script.read_text(encoding="utf-8"):
        failures.append("infra/01_enable_apis_and_iam.sh is missing --condition=None on IAM bindings")

    nb_path = root / "notebooks" / "01_day_in_the_life_dsa_walkthrough.ipynb"
    if nb_path.exists():
        nb_text = nb_path.read_text(encoding="utf-8")
        if "DataprocSparkSession" in nb_text and "finally:" not in nb_text:
            failures.append("Spark Connect cell in notebook does not wrap spark.stop() in try/finally")

    validator = root / "tests" / "validate_project.py"
    if validator.exists():
        res = subprocess.run([sys.executable, str(validator)], capture_output=True, text=True)
        if res.returncode != 0:
            failures.append(f"tests/validate_project.py failed:\n{res.stdout}\n{res.stderr}")
        else:
            print(res.stdout.strip())

    if failures:
        for item in failures:
            print(f"[FAIL] {item}", file=sys.stderr)
        return 1

    print("[PASS] Budget Guard preflight checks passed ($0 cloud spend).")
    return 0


def resolve_project_and_dataset(args: argparse.Namespace) -> tuple[str, str]:
    env_vals = load_env_file(ROOT / ".env")
    project_id = getattr(args, "project_id", None) or env_vals.get("PROJECT_ID", "")
    dataset = getattr(args, "dataset", None) or env_vals.get("BQ_DATASET", "auraretail_ds")
    validate_identifiers(project_id, dataset)
    return project_id, dataset


def cmd_run_sql(args: argparse.Namespace) -> int:
    project_id, dataset = resolve_project_and_dataset(args)
    sql_path = Path(args.file)
    if not sql_path.is_absolute():
        sql_path = ROOT / sql_path
    rendered = render_sql_template(sql_path.read_text(encoding="utf-8"), project_id, dataset)
    statements = split_sql_statements(rendered)
    max_bytes = int(args.max_mb * BYTES_PER_MB)

    total_bytes = 0
    for idx, stmt in enumerate(statements, start=1):
        info = dry_run_statement(stmt, project_id, bq_bin=args.bq_bin)
        total_bytes += info["total_bytes"]
        print(
            f"[Statement {idx}/{len(statements)}] status={info['status']} "
            f"est={info['estimated_mb']} MB (~${info['estimated_usd']})"
        )
        if info["total_bytes"] > max_bytes:
            print(
                f"[BLOCKED] Statement {idx} exceeds budget cap of {args.max_mb} MB.",
                file=sys.stderr,
            )
            return 2

    if total_bytes > max_bytes:
        print(
            f"[BLOCKED] Combined script scan ({round(total_bytes / BYTES_PER_MB, 3)} MB) "
            f"exceeds budget cap of {args.max_mb} MB.",
            file=sys.stderr,
        )
        return 2

    if not args.execute:
        print(
            f"[DRY-RUN ONLY] {len(statements)} statements checked. "
            f"Re-run with --execute to run in BigQuery."
        )
        return 0

    for idx, stmt in enumerate(statements, start=1):
        is_model_train = "CREATE" in stmt.upper() and "MODEL" in stmt.upper()
        note = " (training BQML model; may take 1-3 min...)" if is_model_train else ""
        print(f"==> Executing statement {idx}/{len(statements)}{note}...", flush=True)
        out = execute_statement(stmt, project_id, bq_bin=args.bq_bin, output_format="prettyjson")
        if out.strip():
            print(out.strip(), flush=True)
    return 0


def cmd_check_gate(args: argparse.Namespace) -> int:
    raw = Path(args.eval_json).read_text(encoding="utf-8") if args.eval_json else sys.stdin.read()
    try:
        rows = extract_json_value(raw, "[")
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    passed, msg = evaluate_churn_gate(rows, min_roc_auc=args.min_roc_auc, min_f1=args.min_f1)
    print(msg)
    return 0 if passed else 1


def cmd_audit_spend(args: argparse.Namespace) -> int:
    project_id, _ = resolve_project_and_dataset(args)
    if not REGION_VIEW_RE.match(args.region_view):
        raise ValueError(f"Invalid INFORMATION_SCHEMA region view: {args.region_view!r}")
    audit_sql = (
        "SELECT "
        "COUNT(*) AS job_count, "
        "ROUND(SUM(total_bytes_billed) / POW(1024, 2), 3) AS mb_billed_24h "
        f"FROM `{project_id}`.`{args.region_view}`.INFORMATION_SCHEMA.JOBS_BY_USER "
        "WHERE creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)"
    )
    info = dry_run_statement(audit_sql, project_id, bq_bin=args.bq_bin)
    print(f"[Audit Dry-Run] est={info['estimated_mb']} MB (~${info['estimated_usd']})")
    if info["total_bytes"] > int(args.max_mb * BYTES_PER_MB):
        print("[BLOCKED] Audit query exceeds --max-mb cap.", file=sys.stderr)
        return 2
    print(execute_statement(audit_sql, project_id, bq_bin=args.bq_bin, output_format="prettyjson").strip())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Budget-guarded BigQuery & BQML runner.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("preflight", help="Run zero-cost local preflight checks.")

    run_p = sub.add_parser("run-sql", help="Dry-run and optionally execute a SQL template.")
    run_p.add_argument("--file", required=True, help="Path to SQL template file.")
    run_p.add_argument("--project-id", help="Override PROJECT_ID from .env.")
    run_p.add_argument("--dataset", help="Override BQ_DATASET from .env.")
    run_p.add_argument("--max-mb", type=float, default=500.0, help="Max allowed MB per run (default: 500).")
    run_p.add_argument("--execute", action="store_true", help="Execute statements after passing dry-run.")
    run_p.add_argument("--bq-bin", default="bq", help="Path to bq executable.")

    gate_p = sub.add_parser("check-gate", help="Validate ML.EVALUATE JSON metrics against thresholds.")
    gate_p.add_argument("--eval-json", help="Path to ML.EVALUATE JSON file (defaults to stdin).")
    gate_p.add_argument("--min-roc-auc", type=float, default=0.70, help="Minimum ROC-AUC (default: 0.70).")
    gate_p.add_argument("--min-f1", type=float, default=0.45, help="Minimum F1 score (default: 0.45).")

    audit_p = sub.add_parser("audit-spend", help="Query 24h BigQuery bytes billed via INFORMATION_SCHEMA.")
    audit_p.add_argument("--project-id", help="Override PROJECT_ID from .env.")
    audit_p.add_argument("--region-view", default="region-us", help="BigQuery region view (default: region-us).")
    audit_p.add_argument("--max-mb", type=float, default=100.0, help="Max allowed MB for audit query.")
    audit_p.add_argument("--bq-bin", default="bq", help="Path to bq executable.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "preflight":
        return run_preflight()
    if args.command == "run-sql":
        return cmd_run_sql(args)
    if args.command == "check-gate":
        return cmd_check_gate(args)
    if args.command == "audit-spend":
        return cmd_audit_spend(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
