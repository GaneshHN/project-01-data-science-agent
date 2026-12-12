# Project 1: Agents for Data Scientists on Gemini (BigQuery & Colab Enterprise)

> **Part 1 of the 5-Part Enterprise Agentic Data Science Series on Google Cloud**
>
> **Series Arc:**
> **Part 1: Gemini Data Science Agent (This Repo)** → Part 2: Knowledge Catalog & Context Sets → Part 3: Borderless Lakehouse (Iceberg) → Part 4: AlloyDB Lakehouse Federation & Sync → Part 5: ADK + MCP Toolbox (Java) Multi-Agent Research Graph

![Gemini Data Science Agent Architecture](docs/images/architecture_diagram.jpg)

## Overview

This repository provides a **complete, reproducible, end-to-end implementation** demonstrating a *day in the life* of a Data Scientist using Google Cloud’s **Gemini Data Science Agent** inside **BigQuery Studio** and **Colab Enterprise** (default model: **Gemini 3.0 Flash**).

Using a realistic omnichannel retail domain (**AuraRetail** — 5,000 customers, orders, support tickets, web events, and a local marketing campaigns CSV with deliberate real-world data hygiene and semantic traps), you will drive **all four documented execution backends** from natural language prompts and executable code:

| Time of Day | Stage | Surface / Engine | DSA Prompt Keyword |
|---|---|---|---|
| **9:00 AM** | Visual Discovery & Join Prototyping | BigQuery Data Canvas (DAG) | Natural Language SQL |
| **10:30 AM** | EDA, Null/Outlier Audit & CSV Merge | Python Runtime (`pandas`, `seaborn`) | *(Default)* |
| **12:30 PM** | Zero-Copy Feature Engineering & ML | BigQuery DataFrames 2.0 (`bigframes`) | `"BigFrames"` / `"BigQuery DataFrames"` |
| **2:30 PM** | Persistent ML, Shapley XAI & Forecasting | BigQuery ML (`BOOSTED_TREE`, `ARIMA_PLUS`) | `"SQL"` / `"BigQuery ML"` |
| **4:00 PM** | Distributed Behavioral Segmentation | Managed Service for Apache Spark 4.0 | `"PySpark"` / `"Apache Spark"` |
| **5:00 PM** | The Semantic Gap Audit | `INFORMATION_SCHEMA` Diagnostic | *Sets up Part 2 (Knowledge Catalog)* |

![Day in the Life Workflow](docs/images/day_in_the_life_workflow.jpg)

---

## Repository Structure

```text
project-01-data-science-agent/
├── .agents/skills/
│   ├── auraretail-dsa-lab/                    # Interactive 8-stage guided lab skill
│   └── gcp-ds-budget-guard/                   # Dry-run BigQuery budget guard, BQML runner & quality gate
├── config/
│   └── custom_instructions.md                 # Enterprise Gemini Custom Instructions for Colab Enterprise
├── data/
│   ├── generate_auraretail_data.py            # Zero-dependency Python synthetic dataset generator
│   └── sample_marketing_campaigns.csv         # Local CSV for DSA "+" / Upload workflow
├── infra/
│   ├── 01_enable_apis_and_iam.sh              # Enables required GCP APIs & least-privilege IAM roles
│   ├── 02_load_bigquery_dataset.sh            # Generates data, loads BigQuery tables & analytics views
│   └── 99_cleanup.sh                          # Clean dataset teardown script
├── sql/
│   ├── 01_create_analytics_views.sql          # Customer-360 feature view + daily regional revenue view
│   ├── 02_bqml_churn_model.sql                # BOOSTED_TREE_CLASSIFIER + ML.EVALUATE + ML.EXPLAIN_PREDICT
│   └── 03_bqml_revenue_forecast.sql           # Multi-region ARIMA_PLUS forecasting + ML.EXPLAIN_FORECAST
├── notebooks/
│   ├── 01_day_in_the_life_dsa_walkthrough.ipynb  # Complete runnable Colab Enterprise notebook
│   └── dsa_prompt_playbook.md                 # Copy-paste prompts & keyword triggers for DSA & Data Canvas
├── docs/
│   ├── IMPLEMENTATION_GUIDE.md                # Step-by-step hands-on execution & screenshot checklist
│   └── images/                                # Architecture, workflow, and semantic-gap diagrams
├── tests/
│   ├── test_budget_runner.py                # Offline unit tests for gcp-ds-budget-guard
│   └── validate_project.py                    # Local syntax, data integrity, notebook & zero-secret checks
├── .env.example                               # Configuration template (copy to .env; never commit secrets)
└── requirements.txt                           # Python dependencies (bigframes>=2.0.0, Spark Connect, etc.)
```

---

## Quickstart (5 Minutes to Live Data in BigQuery)

### 1. Configure Environment
```bash
cp .env.example .env
# Edit .env with your PROJECT_ID, REGION (e.g., us-central1), and PRINCIPAL_EMAIL
```

### 2. Enable APIs & Least-Privilege IAM Roles
```bash
./infra/01_enable_apis_and_iam.sh
```

### 3. Generate Synthetic Data & Load into BigQuery
```bash
./infra/02_load_bigquery_dataset.sh
```

### 4. Launch the Data Science Agent Walkthrough
Follow the full step-by-step guide in **[`docs/IMPLEMENTATION_GUIDE.md`](docs/IMPLEMENTATION_GUIDE.md)** to:
1. Open **BigQuery Studio → Data Canvas** for visual DAG discovery.
2. Import [`notebooks/01_day_in_the_life_dsa_walkthrough.ipynb`](notebooks/01_day_in_the_life_dsa_walkthrough.ipynb) into **BigQuery Studio → Notebooks**.
3. Apply [`config/custom_instructions.md`](config/custom_instructions.md) and test live agentic planning with [`notebooks/dsa_prompt_playbook.md`](notebooks/dsa_prompt_playbook.md).

### 5. Local Validation (No Cloud Spend Required)
```bash
python3 tests/validate_project.py
python3 -m unittest discover -s tests -v
```

### 6. Budget-Guarded BQML Execution (`gcp-ds-budget-guard`)
Use the built-in [`.agents/skills/gcp-ds-budget-guard/SKILL.md`](.agents/skills/gcp-ds-budget-guard/SKILL.md) skill (or run its CLI directly) to enforce dry-run scan byte caps, validate `ML.EVALUATE` quality gates, and audit 24h BigQuery bytes billed:
```bash
# 1. Offline preflight ($0 spend)
python3 .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py preflight

# 2. Dry-run cost gate ($0 spend) & budget-approved BQML execution
python3 .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py run-sql --file sql/02_bqml_churn_model.sql --max-mb 500
python3 .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py run-sql --file sql/02_bqml_churn_model.sql --max-mb 500 --execute

# 3. Model quality gate & 24h spend audit
bq --quiet --project_id="${PROJECT_ID}" query --use_legacy_sql=false --format=json \
  "SELECT * FROM ML.EVALUATE(MODEL \`${PROJECT_ID}.${BQ_DATASET}.churn_boosted_tree_v1\`)" \
  | python3 .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py check-gate
python3 .agents/skills/gcp-ds-budget-guard/scripts/bqml_budget_runner.py audit-spend
```

Install this skill in any other repository via:
```bash
npx skills add GaneshHN/project-01-data-science-agent --skill gcp-ds-budget-guard
```

### 7. Teardown
```bash
./infra/99_cleanup.sh
```

---

## Interactive Guided Lab (Antigravity / Agent Skill)

Instead of reading a static codelab, this repository ships with an **interactive Agent Skill** at [`.agents/skills/auraretail-dsa-lab/SKILL.md`](.agents/skills/auraretail-dsa-lab/SKILL.md).

1. Clone this repository and open it in **Antigravity** (or Claude Code / Cursor / Codex).
2. Type:
   > **`Start the lab`** *(or: "Walk me through Project 1 interactively")*
3. The agent will brief you on what you'll learn and build, ask your preferences (Co-pilot vs. Self-Paced), and guide you stage-by-stage with Yes/No confirmations, live verification checks, and built-in troubleshooting.

> **Ready to use this on your own GCP project?** Install the decoupled **Tier 2 utility skill** [`gcp-bq-ds-workflow`](https://github.com/AbiramiSukumaran/gcp-agentic-data-skills/tree/main/skills/gcp-bq-ds-workflow) in any repository (`npx skills add AbiramiSukumaran/gcp-agentic-data-skills --skill gcp-bq-ds-workflow`).

## Security Note
This repository intentionally contains **zero credentials, project IDs, or PII**. All cloud identifiers are parameterized via `.env` (gitignored).
