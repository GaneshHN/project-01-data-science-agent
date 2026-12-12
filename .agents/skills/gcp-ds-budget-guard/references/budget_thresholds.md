# BigQuery Budget & Evaluation Threshold Reference

Use this reference when sizing `--max-mb`, reviewing `ML.EVALUATE` quality gates,
or auditing cloud spend during Project 1.

---

## 1. BigQuery On-Demand Scan Estimates

- **Standard On-Demand Pricing Reference:** ~`\$6.25 per TiB` (`1,099,511,627,776` bytes) scanned after the monthly free tier (check current Google Cloud BigQuery pricing for your region).
- **AuraRetail (`seed=42`, `5,000` customers) Expected Footprint:**
  - `customers`: `5,000` rows (~`0.4 MB`)
  - `orders`: `29,300` rows (~`2.5 MB`)
  - `support_tickets`: `2,493` rows (~`0.2 MB`)
  - `web_events`: `43,614` rows (~`3.0 MB`)
  - Total raw warehouse footprint is **under 10 MB**, so a default `--max-mb 500` gate gives generous headroom for joins and `BQML` iterations while blocking accidental multi-gigabyte scans on real production datasets.
- **Metadata Queries (`$0`):** Querying `<project>.<dataset>.__TABLES__` returns exact row counts and table sizes without scanning table data.

---

## 2. Default BQML Quality Gate Thresholds (`check-gate`)

| Model | Metric | Default Minimum | Rationale |
|---|---|---|---|
| `churn_boosted_tree_v1` | `roc_auc` | `0.70` | Synthetic logistic churn driver should clearly separate churners from non-churners. |
| `churn_boosted_tree_v1` | `f1_score` | `0.45` | With ~19.3% positive churn rate and `AUTO_CLASS_WEIGHTS = TRUE`, catches imbalanced precision/recall collapse. |

---

## 3. High-Risk Idle Cost Checklist (Prevent Credit Drain)

1. **Colab Enterprise Runtimes:** Disconnect and delete idle `e2-standard-4` runtimes immediately after running notebook cells.
2. **Managed Apache Spark 4.0 (Spark Connect):** Always keep `spark.stop()` inside a `try ... finally` block; serverless sessions bill while active until idle timeout.
3. **BigFrames 2.0:** Keep `bpd.options.bigquery.allow_large_results = False` to avoid unexpected temporary table materialization.
4. **Teardown:** Run `./infra/99_cleanup.sh` once screenshots and evaluations are complete.
