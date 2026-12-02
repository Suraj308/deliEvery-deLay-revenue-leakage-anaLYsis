# Delivery Delay & Revenue Leakage Analysis

**Stack:** MySQL 8, Python, Pandas, scikit-learn, Power BI  
**Dataset:** Brazilian E-Commerce Public Dataset by Olist  
**Business question:** *Why do late deliveries cost an e-commerce company money, and what should it fix first?*

## 1. Executive problem

Management knows that some orders arrive after the promised date, but does not know:

1. How often late delivery happens and where it is concentrated.
2. Whether late first orders are associated with weaker reviews and lower repeat purchase.
3. Whether late orders can be identified before shipping so operations can intervene early.
4. Which sellers should be fixed first and how much repeat revenue could plausibly be recovered.

This project is deliberately built as **decision analytics**, not only as a dashboard. The flow is:

**SQL → KPI diagnosis → customer retention → predictive risk → intervention simulation → Power BI recommendation.**

## 2. Why this dataset

The Olist dataset contains about 100k orders across nine related CSVs covering orders, customers, products, sellers, payments, reviews and Brazilian ZIP-code geolocation. Olist explicitly provides `customer_unique_id` to identify repurchases across orders. The dataset covers 2016–2018. See the source documentation linked below.

Source: [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)

Reference documentation used for the relational schema:
- https://github.com/aduverger/olist/blob/master/data/README.md
- https://www.kaggle.com/olistbr/brazilian-ecommerce/metadata

**Do not commit the raw Olist CSVs to GitHub.** Download them from Kaggle and place them in `data/raw/`.

## 3. Repository structure

```text
Delivery_Delay_Revenue_Leakage_Analysis/
├── data/
│   ├── raw/                         # 9 Olist CSVs; not committed
│   └── sample/                      # optional local smoke-test fixtures
├── sql/
│   ├── 00_create_database.sql
│   ├── 01_create_tables.sql
│   ├── 02_indexes.sql
│   ├── 03_core_views.sql
│   ├── 04_analysis_queries.sql
│   ├── 05_risk_features.sql
│   └── 06_dashboard_exports.sql
├── python/
│   ├── pipeline.py                  # pure-Python analysis pipeline
│   ├── train_risk_model.py          # time-split risk model
│   └── revenue_recovery_simulation.py
├── notebooks/
│   └── 03_late_delivery_risk_model.ipynb
├── dashboard/
│   ├── power_bi_build_guide.md
│   ├── dax_measures.md
│   └── data_model.md
├── report/
│   ├── client_deck_outline.md
│   └── resume_bullets_template.md
└── requirements.txt
```

## 4. Data download

Download the nine CSVs from Kaggle:

```text
olist_customers_dataset.csv
olist_geolocation_dataset.csv
olist_order_items_dataset.csv
olist_order_payments_dataset.csv
olist_order_reviews_dataset.csv
olist_orders_dataset.csv
olist_products_dataset.csv
olist_sellers_dataset.csv
product_category_name_translation.csv
```

Put them in `data/raw/` without renaming them.

## 5. MySQL setup

Use **MySQL 8.0+** and MySQL Workbench.

### Step 1 — create database

Run:

```sql
SOURCE sql/00_create_database.sql;
```

### Step 2 — create tables

Run:

```sql
SOURCE sql/01_create_tables.sql;
SOURCE sql/02_indexes.sql;
```

Then use Workbench's **Table Data Import Wizard** to import each CSV into the matching table. This is the easiest path on Windows.

Alternatively, use `LOAD DATA LOCAL INFILE` after enabling local-infile in your MySQL client/server.

### Step 3 — build analysis views

```sql
SOURCE sql/03_core_views.sql;
```

Important modeling rule: `order_items` and `order_payments` are one-to-many from orders. Aggregate each to the required grain before joining or revenue will be double-counted.

The project intentionally keeps:

- `order_master`: **one row per order**
- `seller_order_master`: **one row per order-seller pair**

Do not assign one seller to an order using `MIN(seller_id)` for seller performance. A single order can contain products from multiple sellers.

## 6. Run SQL analysis

Open `sql/04_analysis_queries.sql`. It contains:

- late-delivery buckets vs average review score;
- first-order late vs repeat purchase with a fixed repeat-observation window;
- monthly revenue, orders, AOV and MoM growth using `LAG`;
- RFM segmentation using `NTILE(5)`;
- seller scorecard using `RANK`;
- state-level late rate;
- freight cost as a percent of item price by category.

The repeat-rate query uses a **180-day observation window** instead of simply asking whether a customer ever returned. This reduces right-censoring because orders close to the dataset end have less time to generate a second order.

## 7. Run the predictive model

The Python model predicts `late_order` **at purchase time**.

Install:

```bash
pip install -r requirements.txt
```

Export the features from MySQL using `sql/05_risk_features.sql` or run the pure-Python pipeline below.

Then:

```bash
python python/train_risk_model.py --input outputs/model/order_risk_features.csv
```

The script:

- creates a chronological train/test split;
- compares Logistic Regression and HistGradientBoostingClassifier;
- reports ROC-AUC and PR-AUC;
- measures the fraction of late orders captured in the top 10% riskiest predictions;
- saves model metrics and test predictions.

### Leakage rules

Allowed features are known at or immediately after purchase and before the delivery outcome:

- customer state;
- seller state / seller count;
- same-state / cross-state information;
- seller-to-customer distance from ZIP geolocation;
- item count and price;
- freight value;
- product weight / dimensions;
- promised delivery days;
- purchase month and weekday;
- seller historical late rate **calculated only from earlier orders**.

Do **not** use actual delivery date, review score, actual shipping duration or any post-purchase outcome as a model feature.

## 8. Revenue-recovery simulation

Run:

```bash
python python/revenue_recovery_simulation.py --analysis outputs/dashboard/analysis_bundle.pkl
```

The simulation estimates the upside from reducing late first orders at the worst sellers. It evaluates 25%, 50% and 75% late-rate reduction scenarios.

Core logic:

```text
prevented late first-order events
× observed repeat-rate uplift (on-time − late)
× observed average second-order value
= estimated incremental repeat revenue
```

The simulation is **not a causal claim**. It is a scenario model. The README, dashboard and deck explicitly label its assumptions.

## 9. Pure-Python path (no MySQL required after downloading data)

For a faster portfolio build, run:

```bash
python python/pipeline.py --data-dir data/raw --output-dir outputs
```

This path reproduces the main analysis in Pandas and writes Power BI-ready CSVs into `outputs/dashboard/`.

It also writes `outputs/model/order_risk_features.csv`, which feeds the model script.

## 10. Power BI

Open `dashboard/power_bi_build_guide.md` and build four report pages:

1. **Executive Summary** — total orders, late %, revenue, AOV, review score, repeat rate, revenue-at-risk scenarios.
2. **Delivery Performance** — monthly late rate, delay distribution, state map, freight share and category performance.
3. **Retention & Customers** — cohort heatmap, RFM segments, on-time vs late first-order retention.
4. **Seller Drill-down** — seller scorecard, ranking, late-rate trend, revenue and risk concentration.

Use `dashboard/dax_measures.md` for the measures and `dashboard/data_model.md` for the star-schema plan.

## 11. Final client story

Your final 5–6 slide narrative should be:

1. **Problem:** late delivery is an operational issue with possible downstream customer-value impact.
2. **Diagnosis:** late orders are concentrated by seller, geography and product/logistics characteristics.
3. **Customer impact:** late first-order customers have a different repeat pattern; report the measured gap with confidence intervals or a clear caveat.
4. **Prediction:** the model identifies a high-risk slice of orders early; report ROC-AUC, PR-AUC and top-decile capture.
5. **Intervention simulation:** fixing a small group of sellers produces a scenario range, not a fabricated point estimate.
6. **Recommendation:** prioritize sellers by a combination of late rate, order volume and revenue/customer-value exposure.

## 12. What to put on the resume

Only replace placeholders after actually running the project. The intended structure is:

```text
Delivery Delay & Revenue Leakage Analysis | SQL, Power BI, Python
• Joined 9 relational tables in MySQL using CTEs/window functions across ~100k orders; quantified delivery-delay patterns and their relationship with reviews and repeat purchases.
• Built a 4-page Power BI dashboard with cohort retention, RFM segments and seller scorecards; identified the highest-priority seller/state pockets for intervention.
• Trained a leakage-safe late-delivery risk model (AUC [Z]) and simulated 25–75% improvements at the worst sellers, estimating [X]% repeat-revenue recovery under explicit assumptions.
```

**Never invent `[X]`, `[Y]` or `[Z]`.** Run the analysis and paste the measured numbers.

## 13. Interview questions you should be ready for

- Why is `customer_unique_id` necessary for repeat-customer analysis?
- Why did you aggregate payments/items before joining?
- Why use a time split instead of a random split?
- How did you prevent target leakage?
- Why report PR-AUC in addition to ROC-AUC?
- Why is top-decile capture operationally useful?
- Why is the revenue simulation not a causal estimate?
- Why might seller late rate be unstable for low-volume sellers?
- Why do you need a fixed follow-up window for retention?
- How would you deploy the risk model into an actual marketplace workflow?

## 14. Known limitations

The Olist data ends in 2018 and is observational/anonymized. Repeat purchasing is relatively sparse, and customers near the dataset end have less opportunity to return. Delivery delay and repeat purchasing are **correlated, not proven causal**. Seller-level estimates can be noisy for low-volume sellers. The recovery simulation therefore presents scenarios and assumptions rather than claiming guaranteed recovered revenue.

## 15. Data source

Brazilian E-Commerce Public Dataset by Olist on Kaggle:  
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
