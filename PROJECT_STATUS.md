# Project status

## Built

- MySQL database/schema for all 9 Olist CSVs
- Indexes and data-quality checks
- Order-level and seller-order analytical views
- Late delivery, review, retention, monthly KPI, RFM, seller and state SQL analyses
- Leakage-aware purchase-time risk features
- Logistic Regression + HistGradientBoosting time-split model
- ROC-AUC, PR-AUC and top-decile capture evaluation
- 25% / 50% / 75% seller-improvement revenue-recovery simulation
- Power BI star-schema specification, DAX measures and page design
- Client-style six-slide storyline
- Resume bullet template with placeholders for real measured metrics
- Small synthetic fixture for smoke testing

## Still requires the real Olist data

The project intentionally does **not** ship the 120MB+ raw Olist dataset. Download it from Kaggle into `data/raw/` and run the pipeline.

## Still requires Power BI Desktop

The repository provides the data extracts, model design, DAX and theme. Build/save the actual `.pbix` file locally after the real analysis has been run.

## Important

The small fixture under `data/sample/` is synthetic and exists only to validate code paths. Never use its metrics on a resume.
