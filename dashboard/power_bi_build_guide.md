# Power BI build guide

## Page 1 — Executive Summary

### Top cards
- Total Orders
- Revenue
- Late %
- On-Time %
- AOV
- Avg Review

### Main visuals
1. Line chart: monthly revenue + late % as a tooltip.
2. Clustered column: on-time vs late average review.
3. Scenario chart: estimated recovered repeat revenue under 25%, 50%, 75% seller late-rate reduction.
4. Small table: top 10 intervention sellers with delivered orders, late %, revenue.

**Page takeaway note:**
> Delivery performance is not equally distributed; prioritize high-volume sellers where late orders overlap with customer-value exposure.

## Page 2 — Delivery Performance

Visuals:
- KPI cards: delivered orders, late %, average delay.
- Filled map: customer state + late %.
- Histogram/column: delay bucket.
- Line chart: monthly late %.
- Bar chart: freight % of item price by category.

Slicers:
- Date
- Customer state
- Product category
- Seller

## Page 3 — Retention & Customers

Visuals:
- Cohort heatmap: cohort month × month index, retention %.
- 100% stacked bar: RFM segment mix.
- Bar chart: 180-day repeat rate for first order delivered on-time vs late.
- Scatter: seller late rate vs seller revenue, sized by delivered orders.

**Important:** Label the first-order retention chart as an observational association, not a causal effect.

## Page 4 — Seller Drill-down

Create a matrix with:
- seller_id
- delivered orders
- late %
- average delay
- revenue
- rank

Add:
- seller slicer;
- monthly trend;
- late-rate distribution;
- intervention scenario card.

Use conditional formatting to highlight high late-rate + high-volume sellers.

## Suggested theme

Use a restrained consulting style:
- white background;
- dark neutral typography;
- one accent color;
- minimal borders;
- clear source/assumption footnotes.

The visual hierarchy should make the recommendation obvious without requiring the reader to inspect every chart.
