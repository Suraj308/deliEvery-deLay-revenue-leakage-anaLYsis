USE olist_analytics;

-- Run each SELECT and export the result to CSV for Power BI if you prefer a CSV-import workflow.

-- dashboard_orders.csv
SELECT * FROM order_master;

-- dashboard_sellers.csv
WITH kpi AS (
    SELECT
        seller_id,
        COUNT(*) AS delivered_orders,
        AVG(late_order) AS late_rate,
        AVG(delay_days) AS avg_delay_days,
        SUM(gross_value) AS revenue
    FROM seller_order_master
    GROUP BY seller_id
)
SELECT * FROM kpi WHERE delivered_orders >= 50;

-- dashboard_states.csv
SELECT
    customer_state,
    COUNT(*) AS delivered_orders,
    AVG(late_order) AS late_rate,
    AVG(delay_days) AS avg_delay_days,
    AVG(review_score) AS avg_review
FROM order_master
GROUP BY customer_state;

-- dashboard_customer_rfm.csv
WITH customer_rfm AS (
    SELECT
        customer_unique_id,
        DATEDIFF((SELECT MAX(order_purchase_timestamp) FROM order_master), MAX(order_purchase_timestamp)) AS recency_days,
        COUNT(*) AS frequency,
        SUM(COALESCE(payment_value, gross_value)) AS monetary
    FROM order_master
    GROUP BY customer_unique_id
), scored AS (
    SELECT *,
        NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
        NTILE(5) OVER (ORDER BY frequency ASC) AS f_score,
        NTILE(5) OVER (ORDER BY monetary ASC) AS m_score
    FROM customer_rfm
)
SELECT *,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN r_score >= 4 AND f_score >= 3 THEN 'Loyal / Active'
        WHEN r_score >= 4 AND f_score <= 2 THEN 'New / Promising'
        WHEN r_score <= 2 AND f_score >= 3 THEN 'At Risk'
        ELSE 'Needs Attention'
    END AS rfm_segment
FROM scored;
