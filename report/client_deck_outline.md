# Client-style 6-slide deck

## Slide 1 — The business question
**Title:** Late delivery may be a customer-value problem, not just an operations problem

Include:
- ~100k-order dataset description;
- business questions;
- analytical flow: diagnose → explain → predict → prioritize.

## Slide 2 — Where is the delivery problem?
**Title:** Late orders concentrate in specific sellers, states and logistics profiles

Show:
- late-rate by state;
- top seller scorecard;
- monthly late-rate trend.

Message template:
> A relatively small set of seller/state pockets accounts for a disproportionate share of late-order exposure.

Replace with the measured finding after running the SQL.

## Slide 3 — What happens to the customer?
**Title:** Late first orders are associated with a different repeat-purchase pattern

Show:
- 180-day repeat rate: on-time vs late first orders;
- review score by delay bucket;
- cohort retention heatmap.

Footnote:
> Association only; the observational data does not identify causality.

## Slide 4 — Can we intervene before delivery fails?
**Title:** A purchase-time risk model can rank orders before the outcome is known

Show:
- Logistic Regression vs HistGradientBoosting;
- ROC-AUC;
- PR-AUC;
- top-decile capture of late orders.

Interview language:
> The model is designed for ranking operational attention, not for predicting an exact delivery date.

## Slide 5 — What should management fix first?
**Title:** Prioritize a small set of high-volume sellers with elevated late rates

Show:
- 10-seller scorecard;
- risk/revenue scatter;
- 25/50/75% intervention scenarios.

## Slide 6 — Recommendation
**Title:** Start with targeted seller intervention, then scale risk-based monitoring

Three actions:
1. Seller-level root-cause review for top intervention sellers.
2. Pre-shipping risk queue for the highest-risk orders.
3. Monthly measurement of late %, review score, retention and seller improvement.

Caveat:
> Recovery figures are scenario estimates using observed repeat-rate differences and average second-order value; they are not guaranteed causal revenue.
