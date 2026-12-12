#!/usr/bin/env bash
# Generates AuraRetail synthetic data and loads all 4 tables + analytics views
# into BigQuery. Safe to re-run (uses --replace).
set -euo pipefail

if [[ -f ".env" ]]; then
  # shellcheck disable=SC1091
  source ".env"
fi

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID in .env or environment}"
BQ_DATASET="${BQ_DATASET:-auraretail_ds}"
BQ_LOCATION="${BQ_LOCATION:-US}"
NUM_CUSTOMERS="${NUM_CUSTOMERS:-5000}"

echo "==> Step 1: Generating deterministic AuraRetail dataset (${NUM_CUSTOMERS} customers)..."
python3 data/generate_auraretail_data.py --customers "${NUM_CUSTOMERS}" --seed 42

echo "==> Step 2: Ensuring BigQuery dataset ${PROJECT_ID}:${BQ_DATASET} (${BQ_LOCATION}) exists..."
if ! bq --project_id="${PROJECT_ID}" show --dataset "${PROJECT_ID}:${BQ_DATASET}" >/dev/null 2>&1; then
  bq --project_id="${PROJECT_ID}" mk \
    --dataset \
    --location="${BQ_LOCATION}" \
    --description="AuraRetail omnichannel retail dataset for Gemini Data Science Agent walkthrough (Part 1)" \
    "${PROJECT_ID}:${BQ_DATASET}"
fi

echo "==> Step 3: Loading raw tables into BigQuery..."
bq --project_id="${PROJECT_ID}" load \
  --source_format=CSV \
  --skip_leading_rows=1 \
  --replace \
  "${BQ_DATASET}.customers" \
  data/generated/customers.csv \
  "customer_id:STRING,signup_date:DATE,tenure_days:INT64,region:STRING,age_band:STRING,cust_tier_cd:INT64,primary_channel:STRING,chnl_src_id:INT64,email_opt_in:INT64,last_campaign_id:STRING,churned:INT64"

bq --project_id="${PROJECT_ID}" load \
  --source_format=CSV \
  --skip_leading_rows=1 \
  --replace \
  "${BQ_DATASET}.orders" \
  data/generated/orders.csv \
  "order_id:STRING,customer_id:STRING,order_date:DATE,region:STRING,product_category:STRING,quantity:INT64,gross_amount_usd:FLOAT64,discount_usd:FLOAT64,net_amount_usd:FLOAT64,rev_adj_flg:STRING,order_channel:STRING"

bq --project_id="${PROJECT_ID}" load \
  --source_format=CSV \
  --skip_leading_rows=1 \
  --replace \
  "${BQ_DATASET}.support_tickets" \
  data/generated/support_tickets.csv \
  "ticket_id:STRING,customer_id:STRING,created_date:DATE,issue_category:STRING,resolution_hours:FLOAT64,is_escalated:INT64,csat_score:FLOAT64"

bq --project_id="${PROJECT_ID}" load \
  --source_format=CSV \
  --skip_leading_rows=1 \
  --replace \
  "${BQ_DATASET}.web_events" \
  data/generated/web_events.csv \
  "event_id:STRING,customer_id:STRING,event_timestamp:TIMESTAMP,event_type:STRING,session_duration_sec:INT64,device_type:STRING"

echo "==> Step 4: Creating analytics & time-series views..."
sed -e "s/{{PROJECT_ID}}/${PROJECT_ID}/g" -e "s/{{BQ_DATASET}}/${BQ_DATASET}/g" \
  sql/01_create_analytics_views.sql | bq --project_id="${PROJECT_ID}" query --use_legacy_sql=false

echo "==> Dataset ready! Verify row counts:"
bq --project_id="${PROJECT_ID}" query --use_legacy_sql=false "
SELECT 'customers' AS tbl, COUNT(*) AS row_count FROM \`${PROJECT_ID}.${BQ_DATASET}.customers\`
UNION ALL SELECT 'orders', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.orders\`
UNION ALL SELECT 'support_tickets', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.support_tickets\`
UNION ALL SELECT 'web_events', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.web_events\`
ORDER BY tbl;
"
