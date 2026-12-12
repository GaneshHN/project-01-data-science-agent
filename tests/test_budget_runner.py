#!/usr/bin/env python3
"""Offline unit tests for gcp-ds-budget-guard (zero cloud spend, stdlib only)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SKILL_SCRIPTS = ROOT / ".agents" / "skills" / "gcp-ds-budget-guard" / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

import bqml_budget_runner as runner  # noqa: E402


class BudgetRunnerTests(unittest.TestCase):
    def test_validate_identifiers(self) -> None:
        runner.validate_identifiers("my-gcp-sandbox-123", "auraretail_ds")
        for bad_proj in ("", "YOUR_PROJECT_ID", "your-gcp-project-id", "bad;drop", "UPPER"):
            with self.assertRaises(ValueError):
                runner.validate_identifiers(bad_proj, "auraretail_ds")
        for bad_ds in ("", "ds;drop", "bad-dataset"):
            with self.assertRaises(ValueError):
                runner.validate_identifiers("my-gcp-sandbox-123", bad_ds)

    def test_render_sql_templates_and_split_statements(self) -> None:
        expected_counts = {
            "01_create_analytics_views.sql": 2,
            "02_bqml_churn_model.sql": 4,
            "03_bqml_revenue_forecast.sql": 3,
        }
        for fname, count in expected_counts.items():
            raw = (ROOT / "sql" / fname).read_text(encoding="utf-8")
            rendered = runner.render_sql_template(raw, "demo-proj-123", "auraretail_ds")
            self.assertNotIn("{{", rendered)
            stmts = runner.split_sql_statements(rendered)
            self.assertEqual(len(stmts), count, f"Unexpected statement count in {fname}")

        with self.assertRaises(ValueError):
            runner.render_sql_template("SELECT '{{UNKNOWN}}'", "demo-proj-123", "auraretail_ds")

    def test_split_sql_ignores_comments_and_preserves_quotes(self) -> None:
        sql = "-- comment with ;\nSELECT 'a;b' AS txt;\nSELECT 1;"
        stmts = runner.split_sql_statements(sql)
        self.assertEqual(stmts, ["SELECT 'a;b' AS txt", "SELECT 1"])

    def test_load_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                '# comment\nexport PROJECT_ID="demo-proj-123"\nBQ_DATASET=custom_ds\n',
                encoding="utf-8",
            )
            parsed = runner.load_env_file(env_path)
            self.assertEqual(parsed["PROJECT_ID"], "demo-proj-123")
            self.assertEqual(parsed["BQ_DATASET"], "custom_ds")

    def test_dry_run_parses_warning_prefixed_json_and_pending_model(self) -> None:
        fake_stdout = (
            "RequestsDependencyWarning: urllib3 mismatch\n"
            + json.dumps({"statistics": {"totalBytesProcessed": str(5 * 1024 * 1024)}})
        )
        with patch("bqml_budget_runner.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout=fake_stdout, stderr="")
            info = runner.dry_run_statement("SELECT 1", "demo-proj-123")
            self.assertEqual(info["status"], "OK")
            self.assertEqual(info["estimated_mb"], 5.0)

        with patch("bqml_budget_runner.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(
                returncode=1,
                stdout="",
                stderr="Not found: Model demo-proj-123:auraretail_ds.churn_boosted_tree_v1",
            )
            info = runner.dry_run_statement("SELECT * FROM ML.EVALUATE(MODEL m)", "demo-proj-123")
            self.assertEqual(info["status"], "SKIPPED_MODEL_PENDING")

    def test_cmd_run_sql_blocks_over_budget(self) -> None:
        args = SimpleNamespace(
            file="sql/02_bqml_churn_model.sql",
            project_id="demo-proj-123",
            dataset="auraretail_ds",
            max_mb=10.0,
            execute=True,
            bq_bin="bq",
        )
        over_budget_json = json.dumps({"statistics": {"totalBytesProcessed": str(25 * 1024 * 1024)}})
        with patch("bqml_budget_runner.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout=over_budget_json, stderr="")
            exit_code = runner.cmd_run_sql(args)
            self.assertEqual(exit_code, 2)
            # Only the first dry-run call occurred; execution was blocked.
            self.assertEqual(mock_run.call_count, 1)

    def test_evaluate_churn_gate_and_noisy_json_extraction(self) -> None:
        noisy = (
            "Waiting on bqjob_r123 [0s] ...\n"
            "[0m\n"
            + json.dumps([{"roc_auc": 0.81, "f1_score": 0.56}])
        )
        rows = runner.extract_json_value(noisy, "[")
        ok, msg = runner.evaluate_churn_gate(rows)
        self.assertTrue(ok)
        self.assertIn("PASSED", msg)

        ok, msg = runner.evaluate_churn_gate([{"roc_auc": 0.61, "f1_score": 0.30}])
        self.assertFalse(ok)
        self.assertIn("FAILED", msg)


if __name__ == "__main__":
    unittest.main()
