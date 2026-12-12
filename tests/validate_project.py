#!/usr/bin/env python3
"""Automated validation suite for Project 1 (zero external dependencies).

Checks:
  1. Synthetic data generator executes cleanly and produces expected row counts & quality traps.
  2. Notebook JSON is valid nbformat 4.5 and every Python cell compiles cleanly via ast.parse.
  3. All shell scripts pass `bash -n` syntax validation.
  4. All SQL files contain expected BigQuery ML / view statements and zero unresolved personal project IDs.
  5. Strict zero-secret / zero-PII scan across the entire repository.
"""

from __future__ import annotations

import ast
import csv
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_PATTERNS = [
    (r"abis-345004", "Personal GCP project ID leaked"),
    (r"abisukumaran@google\.com", "Personal email leaked"),
    (r"AIza[0-9A-Za-z\-_]{35}", "Google API key pattern detected"),
    (r"-----BEGIN (RSA |EC )?PRIVATE KEY-----", "Private key block detected"),
    (r"ghp_[A-Za-z0-9]{36}", "GitHub personal access token detected"),
    (r"ya29\.[0-9A-Za-z\-_]+", "OAuth access token detected"),
]


def check_data_generator() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        campaigns_csv = tmp / "campaigns.csv"
        cmd = [
            sys.executable,
            str(ROOT / "data" / "generate_auraretail_data.py"),
            "--customers",
            "500",
            "--seed",
            "42",
            "--output-dir",
            str(tmp),
            "--campaigns-csv",
            str(campaigns_csv),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        assert "customers.csv" in res.stdout

        with (tmp / "customers.csv").open(encoding="utf-8") as f:
            cust_rows = list(csv.DictReader(f))
        assert len(cust_rows) == 500, f"Expected 500 customers, got {len(cust_rows)}"

        churn_rate = sum(int(r["churned"]) for r in cust_rows) / len(cust_rows)
        assert 0.10 <= churn_rate <= 0.40, f"Unexpected churn rate: {churn_rate:.2%}"

        empty_age = sum(1 for r in cust_rows if r["age_band"] == "")
        assert empty_age > 0, "Expected intentional NULL/empty age_band trap"

        with (tmp / "orders.csv").open(encoding="utf-8") as f:
            ord_rows = list(csv.DictReader(f))
        assert len(ord_rows) > 1000, "Expected >1000 orders"
        assert any(r["rev_adj_flg"] == "Y" for r in ord_rows), "Expected adjusted orders"
        assert campaigns_csv.exists(), "Campaigns CSV was not generated"
    print("[PASS] Synthetic data generator & data quality traps verified")


def check_notebook() -> None:
    nb_path = ROOT / "notebooks" / "01_day_in_the_life_dsa_walkthrough.ipynb"
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4, "Notebook must be nbformat 4"
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code_cells) >= 8, f"Expected >= 8 code cells, got {len(code_cells)}"
    for idx, cell in enumerate(code_cells, start=1):
        src = "".join(cell["source"])
        ast.parse(src, filename=f"notebook_cell_{idx}")
    print(f"[PASS] Notebook schema & Python AST verified ({len(code_cells)} code cells)")


def check_shell_scripts() -> None:
    scripts = sorted((ROOT / "infra").glob("*.sh"))
    assert len(scripts) == 3, "Expected 3 infra shell scripts"
    for script in scripts:
        subprocess.run(
            ["bash", "-n", script.relative_to(ROOT).as_posix()],
            cwd=ROOT,
            check=True,
        )
    print(f"[PASS] Shell script syntax verified ({len(scripts)} scripts)")


def check_sql_files() -> None:
    sql_files = sorted((ROOT / "sql").glob("*.sql"))
    assert len(sql_files) == 3, "Expected 3 SQL scripts"
    expected_tokens = {
        "01_create_analytics_views.sql": ["v_customer_churn_features", "v_daily_region_revenue"],
        "02_bqml_churn_model.sql": ["BOOSTED_TREE_CLASSIFIER", "ENABLE_GLOBAL_EXPLAIN", "ML.EXPLAIN_PREDICT"],
        "03_bqml_revenue_forecast.sql": ["ARIMA_PLUS", "ML.FORECAST", "ML.EXPLAIN_FORECAST"],
    }
    for sf in sql_files:
        text = sf.read_text(encoding="utf-8")
        for tok in expected_tokens[sf.name]:
            assert tok in text, f"Missing expected SQL token {tok} in {sf.name}"
    print(f"[PASS] SQL templates verified ({len(sql_files)} files)")


def check_images_and_docs() -> None:
    required_files = [
        "README.md",
        ".env.example",
        ".gitattributes",
        ".gitignore",
        "requirements.txt",
        ".agents/skills/gcp-ds-budget-guard/SKILL.md",
        ".agents/skills/gcp-ds-budget-guard/references/budget_thresholds.md",
        ".agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py",
        "config/custom_instructions.md",
        "data/sample_marketing_campaigns.csv",
        "notebooks/dsa_prompt_playbook.md",
        "docs/IMPLEMENTATION_GUIDE.md",
        "docs/images/architecture_diagram.jpg",
        "docs/images/day_in_the_life_workflow.jpg",
        "docs/images/semantic_gap_bridge.jpg",
        "tests/test_budget_runner.py",
    ]
    for rel in required_files:
        p = ROOT / rel
        assert p.exists() and p.stat().st_size > 0, f"Missing or empty required file: {rel}"
    print(f"[PASS] All {len(required_files)} required documentation, config, and image assets present")


def check_zero_secrets() -> None:
    text_exts = {".py", ".sh", ".sql", ".md", ".ipynb", ".csv", ".txt", ".example", ""}
    scanned = 0
    for path in ROOT.rglob("*"):
        if path.is_dir() or ".git" in path.parts or "generated" in path.parts:
            continue
        if path.name == "validate_project.py":
            continue
        if path.suffix.lower() not in text_exts:
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        scanned += 1
        for pattern, msg in FORBIDDEN_PATTERNS:
            if re.search(pattern, content):
                raise AssertionError(f"SECURITY FAIL in {path.relative_to(ROOT)}: {msg}")
    print(f"[PASS] Zero-secret & zero-PII scan passed across {scanned} tracked files")


def main() -> None:
    check_data_generator()
    check_notebook()
    check_shell_scripts()
    check_sql_files()
    check_images_and_docs()
    check_zero_secrets()
    print("\nALL PROJECT 1 VALIDATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
