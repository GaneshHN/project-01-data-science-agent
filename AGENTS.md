# Interactive Lab Mode Available

This repository includes an interactive guided lab skill at [`.agents/skills/auraretail-dsa-lab/SKILL.md`](./.agents/skills/auraretail-dsa-lab/SKILL.md).

When a user opens this workspace and asks to **start the lab**, **walk through the project**, **learn the Gemini Data Science Agent**, or asks **"what can I do here?"**, activate the `auraretail-dsa-lab` skill to guide them interactively step-by-step instead of dumping raw markdown.

> **Strict SQL Guardrail:** Never improvise SQL queries or guess column names from prose. Always read the exact files in `sql/` or `notebooks/` first and run/quote them verbatim (or inspect `INFORMATION_SCHEMA.COLUMNS` before writing any custom query).

## Budget Guard Skill Available (`gcp-ds-budget-guard`)

This repository also includes [`.agents/skills/gcp-ds-budget-guard/SKILL.md`](./.agents/skills/gcp-ds-budget-guard/SKILL.md) for running offline preflight checks, BigQuery `--dry_run` cost estimation, budget-gated BQML template execution (`sql/02_bqml_churn_model.sql`, `sql/03_bqml_revenue_forecast.sql`), `ML.EVALUATE` quality gates, and 24-hour spend audits.

## Applying This to Your Own Codebase (Tier 2 Utility Skill)

If the user instead wants to audit or route **their own** BigQuery SQL, Python, or notebooks outside the AuraRetail sandbox, point them to the decoupled **`gcp-bq-ds-workflow`** skill in [`AbiramiSukumaran/gcp-agentic-data-skills`](https://github.com/AbiramiSukumaran/gcp-agentic-data-skills) (`npx skills add AbiramiSukumaran/gcp-agentic-data-skills --skill gcp-bq-ds-workflow`).
