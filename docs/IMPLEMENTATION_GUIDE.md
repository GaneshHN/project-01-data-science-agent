# Project 1 — Step-by-Step Implementation & Screenshot Guide

This guide walks you through running **Project 1 (AuraRetail — Gemini Data Science Agent)** end-to-end in your own Google Cloud project, with exact console navigation, validation commands, troubleshooting notes, and a **Screenshot Capture Checklist**.

---

## Prerequisites

1. A Google Cloud project with **Billing enabled** and `gcloud` + `bq` CLI authenticated locally (or use **Cloud Shell**).
2. A Colab Enterprise region that supports the **Data Science Agent** (e.g., `us-central1` — see [Colab Enterprise Locations](https://docs.cloud.google.com/colab/docs/locations)).
3. Python 3.10+ locally (for `data/generate_auraretail_data.py` and `tests/validate_project.py` — stdlib only, no `pip install` needed locally!).

> **Cold-Start Note (Official Doc):** Per [Google Cloud documentation](https://docs.cloud.google.com/colab/docs/use-data-science-agent), the **first time** you invoke the Data Science Agent in a project, initial backend provisioning may take **5–10 minutes**. Subsequent prompts respond in seconds.

---

## Step 1 — Configure `.env` & Enable APIs / IAM

```bash
cp .env.example .env
```
Edit `.env`:
```bash
PROJECT_ID="your-actual-gcp-project-id"
REGION="us-central1"
BQ_DATASET="auraretail_ds"
BQ_LOCATION="US"
PRINCIPAL_EMAIL="user:your-email@domain.com"
```

Run the API & IAM bootstrap script:
```bash
./infra/01_enable_apis_and_iam.sh
```

**What this enables:**
- `bigquery.googleapis.com` — BigQuery core & BigQuery ML
- `cloudaicompanion.googleapis.com` — Gemini for Google Cloud / Data Science Agent
- `dataform.googleapis.com` — Powers BigQuery Studio notebook code assets
- `compute.googleapis.com` & `aiplatform.googleapis.com` — Colab Enterprise runtimes
- `dataproc.googleapis.com` — Managed Service for Apache Spark 4.0 (Spark Connect)
- `dataplex.googleapis.com` — Metadata discovery for BigQuery Data Canvas (and sets up Part 2!)

**Verify IAM & APIs:**
```bash
gcloud services list --enabled --filter="name:(bigquery OR cloudaicompanion OR dataform OR dataproc OR aiplatform)"
```

---

## Step 2 — Generate & Load the AuraRetail Dataset

```bash
./infra/02_load_bigquery_dataset.sh
```

Expected output (with default `--customers 5000 --seed 42`):
- `customers`: `5,000` rows (~21–24% churned, ~4% empty `age_band`, cryptic `cust_tier_cd` & `chnl_src_id`)
- `orders`: ~`25,000+` rows (includes ~0.5% high-spend outliers, ~0.3% negative net amounts, cryptic `rev_adj_flg`)
- `support_tickets`: ~`3,500+` rows (includes ~6% NULL `csat_score`)
- `web_events`: ~`40,000+` rows (90-day session funnel)
- Views created: `v_customer_churn_features` and `v_daily_region_revenue`
- Local CSV ready for DSA upload: `data/sample_marketing_campaigns.csv`

---

## Step 3 — 9:00 AM: Visual Exploration in BigQuery Data Canvas

1. Open **[Google Cloud Console → BigQuery Studio](https://console.cloud.google.com/bigquery)**.
2. Click the **`+`** icon (or drop-down next to **SQL query**) → **Data canvas**.
3. In **Search for data**, type `auraretail_ds` and add `customers`, `orders`, and `support_tickets` to the canvas.
4. On the `customers` node, click **Join** → select `orders` → paste **Prompt 1** from `notebooks/dsa_prompt_playbook.md`.
5. Click **Run**, then click **Visualize** → generate a grouped bar chart of Net Revenue and Churn Rate by Region.
6. 📸 **Capture Screenshot 1** *(see Checklist below)*.

---

## Step 4 — 10:30 AM: Launch Colab Enterprise Notebook & Data Science Agent

1. In **BigQuery Studio**, expand your project → **Notebooks** → click **`⋮` (View actions) → Upload notebook** and select `notebooks/01_day_in_the_life_dsa_walkthrough.ipynb` (do *not* upload `.ipynb` into the runtime's `/content/` Files pane).
2. Confirm your code region matches your supported region (`us-central1`) via **Files → Switch code region** if needed, then click **Connect** (BigQuery Studio automatically provisions a standard **Default runtime** — no custom Colab Enterprise runtime template is required).
   - *Optional (only if your org policy disables default runtimes or prompts for a template):* Create a clean standard template explicitly instead of reusing unrelated project templates:
     ```bash
     source .env
     gcloud colab runtime-templates create \
       --runtime-template-id="auraretail-default-template" \
       --display-name="AuraRetail Default Runtime" \
       --region="${REGION}" \
       --machine-type="e2-standard-4" \
       --project="${PROJECT_ID}"
     ```
3. Click the **Toggle Gemini in Colab** sparkle icon in the toolbar (click **Move to panel** to dock it cleanly on the right).
4. Verify the model selector shows **Gemini 3.0 Flash** (default).
5. Open **Custom Instructions** in Gemini settings and paste the text from `config/custom_instructions.md`.
6. Upload the local marketing CSV: in the Gemini chat box, click **Add to Gemini → Upload** (or type `+`) and select `data/sample_marketing_campaigns.csv`.
7. Reference BigQuery tables: type `@customers`, `@orders`, `@support_tickets` (or click **Add to Gemini → BigQuery tables**).
8. Paste **Prompt 2** from `notebooks/dsa_prompt_playbook.md`, review the generated multi-step plan, and click **Accept & run**.
9. 📸 **Capture Screenshot 2** (DSA plan + Python EDA plots).

---

## Step 5 — 12:30 PM: Scale Zero-Copy with BigQuery DataFrames 2.0

1. In the Gemini chat panel, paste **Prompt 3** (note the `"BigQuery DataFrames"` / `"BigFrames"` keyword trigger), OR run **Stage 3** cells in `01_day_in_the_life_dsa_walkthrough.ipynb`.
2. Inspect the generated code to confirm it uses `bigframes.pandas as bpd`, `bpd.options.bigquery.allow_large_results = False`, `ColumnTransformer`, and `XGBClassifier`.
3. Open **BigQuery → Job History (Personal history)** in a second tab to verify the SQL jobs compiled and executed server-side in BigQuery!
4. 📸 **Capture Screenshot 3** (BigFrames 2.0 Pipeline execution & score output).

---

## Step 6 — 2:30 PM: BigQuery ML SQL, Shapley Explainability & ARIMA_PLUS

1. Paste **Prompt 4** (keywords: `"BigQuery ML"` and `"SQL"`), OR run **Stage 4** cells (or run `sql/02_bqml_churn_model.sql` and `sql/03_bqml_revenue_forecast.sql` directly in a BigQuery SQL tab after substituting `{{PROJECT_ID}}` and `{{BQ_DATASET}}`).
2. Inspect:
   - `ML.EVALUATE` ROC-AUC / Precision / Recall / F1
   - `ML.GLOBAL_EXPLAIN` top feature attributions plot (`recency_days`, `return_rate`, `escalated_tickets`, `avg_csat_score`)
   - `ML.EXPLAIN_PREDICT` per-customer Shapley attributions for high-LTV accounts
   - `ML.FORECAST` 30-day multi-region `ARIMA_PLUS` forecast plot with 95% prediction intervals
3. 📸 **Capture Screenshot 4** (Global feature attributions + 30-day regional ARIMA_PLUS chart).

---

## Step 7 — 4:00 PM: Managed Service for Apache Spark 4.0 Segmentation

1. Paste **Prompt 5** (keywords: `"PySpark"` / `"Managed Service for Apache Spark"`), OR run **Stage 5** cell in `01_day_in_the_life_dsa_walkthrough.ipynb`.
2. Notice the agent generates **Apache Spark 4.0** code using `DataprocSparkSession` (Spark Connect).
3. Wait ~60–90 seconds for the serverless Spark Connect session to spin up; inspect the 4-cohort behavioral summary table (`segment_id`, `avg_ltv_usd`, `avg_recency_days`, `churn_rate_pct`).
4. Ensure `spark.stop()` runs at the end so the serverless session terminates cleanly.
5. 📸 **Capture Screenshot 5** (PySpark Spark Connect session & 4-segment summary output).

---

## Step 8 — 5:00 PM: Expose the Semantic Gap (Part 2 Hook)

1. Run **Stage 6** (`INFORMATION_SCHEMA.COLUMN_FIELD_PATHS`) to confirm `MISSING SEMANTIC DESCRIPTION` on `cust_tier_cd`, `rev_adj_flg`, and `chnl_src_id`.
2. Paste **Prompt 6** into the Data Science Agent chat:
   > *"Calculate last quarter's net revenue for Enterprise VIP customers who were eligible for an exception under our refund policy, using @customers and @orders."*
3. 📸 **Capture Screenshot 6** (Gemini chat panel highlighting the ambiguity / assumption on `cust_tier_cd` and `rev_adj_flg`).

---

## Step 9 — Cleanup (Avoid Lingering Charges)

```bash
./infra/99_cleanup.sh
```
Also verify in **Colab Enterprise → Runtimes** and **Dataproc → Interactive Sessions** that no idle runtimes remain running. Note that BigQuery DataFrames temporary tables in `_anonymous_` automatically expire after **7 days**.

---

## Screenshot Capture Checklist

Save your live GCP Console captures under `docs/images/` as you complete each stage:

| # | Filename to Save | Console Screen to Capture |
|---|---|---|
| 1 | `docs/images/ss_01_data_canvas_dag.png` | BigQuery Data Canvas DAG showing `customers` ⋈ `orders` + regional churn bar chart |
| 2 | `docs/images/ss_02_dsa_plan_and_eda.png` | Colab Enterprise split view: Gemini DSA side panel (Gemini 3.0 Flash) showing auto-generated plan + 3-panel EDA plot |
| 3 | `docs/images/ss_03_bigframes_pipeline.png` | BigQuery DataFrames 2.0 `XGBClassifier` cell output + compiled BigQuery Job History |
| 4 | `docs/images/ss_04_bqml_explain_and_arima.png` | `ML.GLOBAL_EXPLAIN` feature attribution bar chart & 30-day `ARIMA_PLUS` regional forecast plot |
| 5 | `docs/images/ss_05_spark4_segmentation.png` | Managed Service for Apache Spark 4.0 `DataprocSparkSession` PCA + KMeans cohort table |
| 6 | `docs/images/ss_06_semantic_gap_chat.png` | Gemini DSA response to Prompt 6 flagging unknown `cust_tier_cd` / `rev_adj_flg` / refund policy |

---

## Troubleshooting

| Symptom | Root Cause | Fix |
|---|---|---|
| First DSA prompt hangs for several minutes | One-time per-project Data Science Agent backend initialization | Wait 5–10 minutes on first run; subsequent runs are fast |
| `@mention` doesn't show a table in another project | `@mention` searches current project only | Use **Add to Gemini → BigQuery tables** table selector for cross-project tables |
| `BigFrames` raises response size error on `.to_pandas()` | BigQuery DataFrames 2.0 defaults `allow_large_results = False` | Aggregate before `.to_pandas()` or pass `.to_pandas(allow_large_results=True)` |
| Spark Connect fails with `PERMISSION_DENIED` | Missing `roles/dataproc.editor` or `iam.serviceAccounts.actAs` | Re-run `./infra/01_enable_apis_and_iam.sh` and check default compute/Dataproc service account |
| `PySpark` code uses `SparkContext` and errors | Spark Connect does not support legacy RDD/`SparkContext` APIs | Add Custom Instructions or prompt DSA to use DataFrame APIs only |
| Colab Enterprise prompts for a runtime template or fails to create a default runtime | Fresh projects have no custom templates, or org policy disables auto-default runtimes | Click **Connect** for the default runtime in BigQuery Studio, or run `gcloud colab runtime-templates create --runtime-template-id="auraretail-default-template" --display-name="AuraRetail Default Runtime" --region="${REGION}" --machine-type="e2-standard-4" --project="${PROJECT_ID}"` |
