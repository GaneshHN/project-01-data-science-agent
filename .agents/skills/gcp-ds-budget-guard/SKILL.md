---
name: gcp-ds-budget-guard
description: >-
  Enforces BigQuery cost guardrails, cross-platform preflight checks, and
  budget-gated BigQuery ML execution for AuraRetail and other BigQuery + Colab
  Enterprise projects. Use this skill when the user wants to dry-run SQL
  templates, estimate BigQuery scan bytes before running queries, automate
  parameterized BQML scripts safely, verify ML.EVALUATE quality gates, or audit
  recent BigQuery spend and lingering cloud runtimes.
---

# BigQuery & Data Science Agent Budget Guard

Use this workflow whenever executing BigQuery SQL, BigQuery ML models, or
Colab/Spark notebooks under a **careful cloud budget**. It wraps
[bqml_budget_runner.py](./scripts/bqml_budget_runner.py) and pairs with
`auraretail-dsa-lab` to prevent accidental full-table scans, broken placeholders,
or orphaned runtimes.

For pricing formulas, byte limits, and idle-session checklists, consult
[budget_thresholds.md](./references/budget_thresholds.md).

---

## Stage 1 — Zero-Cost Local Preflight (`$0` Spend)

Run offline hygiene checks before touching Google Cloud:

```bash
python .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py preflight
```

Confirm all checks pass:
- LF (`\n`) line endings on `infra/*.sh`
- Zero unresolved `{{PROJECT_ID}}` / `{{BQ_DATASET}}` mistakes or leaked secrets
- Safe `try ... finally: spark.stop()` guard in notebooks using Spark Connect

---

## Stage 2 — Dry-Run Cost Gate Before Any SQL Execution (`$0` Spend)

Never execute a SQL template blindly. Run `run-sql` **without** `--execute`
first so `bq query --dry_run` computes `totalBytesProcessed` and blocks any
query exceeding `--max-mb` (default `500` MB):

```bash
python .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py run-sql \
  --file sql/02_bqml_churn_model.sql \
  --max-mb 500
```

> **Note:** On `CREATE OR REPLACE MODEL` scripts where later `ML.EVALUATE` or
> `ML.FORECAST` statements reference the not-yet-created model, dry-run reports
> `SKIPPED_MODEL_PENDING` for downstream `ML.*` statements while still verifying
> the training query scan size.

---

## Stage 3 — Budget-Approved BQML Execution & Model Quality Gate

Once the dry-run byte estimate is within budget, explicitly pass `--execute`:

```bash
python .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py run-sql \
  --file sql/02_bqml_churn_model.sql \
  --max-mb 500 \
  --execute
```

Then validate `ML.EVALUATE` metrics against minimum quality gates (`roc_auc >= 0.70`,
`f1_score >= 0.45`) using `check-gate`:

```bash
bq --quiet --project_id="${PROJECT_ID}" query --use_legacy_sql=false --format=json \
  "SELECT * FROM ML.EVALUATE(MODEL \`${PROJECT_ID}.${BQ_DATASET}.churn_boosted_tree_v1\`)" \
  | python .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py check-gate
```

Repeat dry-run + `--execute` for `sql/03_bqml_revenue_forecast.sql` if forecasting
is part of the run.

---

## Stage 4 — Spend Audit & Idle-Runtime Check

Inspect recent bytes billed in BigQuery (last 24 hours) and check for active
Dataproc or Colab Enterprise sessions so temporary credits are never drained by
idle resources:

```bash
python .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py audit-spend
```

Then verify in Cloud Console (or CLI) that:
1. No **Colab Enterprise** runtimes remain connected/running.
2. No **Dataproc Interactive Sessions** remain active (`gcloud beta dataproc sessions list --location="${REGION}"`).
3. When finished with the lab, run `./infra/99_cleanup.sh` to delete the dataset.
