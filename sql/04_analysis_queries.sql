USE olist_analytics;

-- 1. Late orders vs review score
SELECT
    delay_bucket,
    COUNT(*) AS orders,
    ROUND(100.0 * AVG(late_order), 2) AS late_rate_pct,
    ROUND(AVG(review_score), 2) AS avg_review
FROM order_master
GROUP BY delay_bucket
ORDER BY FIELD(delay_bucket, 'On time', '1-3 days late', '4+ days late');

-- 2. First-order delay vs second purchase within a fixed 180-day window.
-- This is more defensible than asking whether a customer ever returned because the dataset is right-censored.
WITH base AS (
    SELECT
        customer_unique_id,
        order_id,
        order_purchase_timestamp,
        delay_days,
        late_order,
        payment_value,
        ROW_NUMBER() OVER (
            PARTITION BY customer_unique_id
            ORDER BY order_purchase_timestamp, order_id
        ) AS order_rank
    FROM order_master
),
first_orders AS (
    SELECT * FROM base WHERE order_rank = 1
),
second_orders AS (
    SELECT * FROM base WHERE order_rank = 2
),
eligible_first AS (
    SELECT f.*
    FROM first_orders f
    WHERE f.order_purchase_timestamp <= (
        SELECT MAX(order_purchase_timestamp) FROM order_master
    ) - INTERVAL 180 DAY
),
paired AS (
    SELECT
        f.customer_unique_id,
        CASE WHEN f.late_order = 1 THEN 'Late' ELSE 'On time' END AS first_order_delivery,
        CASE
            WHEN s.order_id IS NOT NULL
             AND s.order_purchase_timestamp <= f.order_purchase_timestamp + INTERVAL 180 DAY
            THEN 1 ELSE 0
        END AS repeated_180d,
        CASE
            WHEN s.order_id IS NOT NULL
             AND s.order_purchase_timestamp <= f.order_purchase_timestamp + INTERVAL 180 DAY
            THEN s.payment_value ELSE NULL
        END AS second_order_value
    FROM eligible_first f
    LEFT JOIN second_orders s
      ON s.customer_unique_id = f.customer_unique_id
)
SELECT
    first_order_delivery,
    COUNT(*) AS customers,
    ROUND(100.0 * AVG(repeated_180d), 2) AS repeat_rate_180d_pct,
    ROUND(AVG(second_order_value), 2) AS avg_second_order_value_among_repeaters
FROM paired
GROUP BY first_order_delivery;

-- 3. Monthly revenue, orders, AOV and MoM revenue growth
WITH monthly AS (
    SELECT
        DATE_FORMAT(order_purchase_timestamp, '%Y-%m-01') AS month,
        COUNT(*) AS orders,
        SUM(COALESCE(payment_value, gross_value)) AS revenue,
        AVG(COALESCE(payment_value, gross_value)) AS aov
    FROM order_master
    GROUP BY DATE_FORMAT(order_purchase_timestamp, '%Y-%m-01')
),
lagged AS (
    SELECT *, LAG(revenue) OVER (ORDER BY month) AS prev_month_revenue
    FROM monthly
)
SELECT
    month,
    orders,
    ROUND(revenue,2) AS revenue,
    ROUND(aov,2) AS aov,
    ROUND(100.0 * (revenue - prev_month_revenue) / NULLIF(prev_month_revenue,0), 2) AS mom_revenue_growth_pct
FROM lagged
ORDER BY month;

-- 4. RFM segmentation
WITH customer_rfm AS (
    SELECT
        customer_unique_id,
        DATEDIFF((SELECT MAX(order_purchase_timestamp) FROM order_master), MAX(order_purchase_timestamp)) AS recency_days,
        COUNT(*) AS frequency,
        SUM(COALESCE(payment_value, gross_value)) AS monetary
    FROM order_master
    GROUP BY customer_unique_id
),
scored AS (
    SELECT
        *,
        NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
        NTILE(5) OVER (ORDER BY frequency ASC) AS f_score,
        NTILE(5) OVER (ORDER BY monetary ASC) AS m_score
    FROM customer_rfm
)
SELECT
    customer_unique_id,
    recency_days,
    frequency,
    ROUND(monetary,2) AS monetary,
    r_score,
    f_score,
    m_score,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN r_score >= 4 AND f_score >= 3 THEN 'Loyal / Active'
        WHEN r_score >= 4 AND f_score <= 2 THEN 'New / Promising'
        WHEN r_score <= 2 AND f_score >= 3 THEN 'At Risk'
        ELSE 'Needs Attention'
    END AS rfm_segment
FROM scored;

-- 5. Seller scorecard: minimum 100 delivered seller-orders to reduce low-volume noise
WITH seller_kpi AS (
    SELECT
        seller_id,
        COUNT(*) AS delivered_orders,
        AVG(late_order) AS late_rate,
        AVG(delay_days) AS avg_delay_days,
        SUM(gross_value) AS revenue,
        AVG(item_value) AS avg_order_item_value
    FROM seller_order_master
    GROUP BY seller_id
), ranked AS (
    SELECT
        *,
        RANK() OVER (ORDER BY late_rate DESC, delivered_orders DESC) AS late_rate_rank
    FROM seller_kpi
    WHERE delivered_orders >= 100
)
SELECT
    seller_id,
    delivered_orders,
    ROUND(100 * late_rate,2) AS late_rate_pct,
    ROUND(avg_delay_days,2) AS avg_delay_days,
    ROUND(revenue,2) AS revenue,
    late_rate_rank
FROM ranked
ORDER BY late_rate_rank
LIMIT 50;

-- 6. Late rate by customer state
SELECT
    customer_state,
    COUNT(*) AS delivered_orders,
    ROUND(100.0 * AVG(late_order), 2) AS late_rate_pct,
    ROUND(AVG(delay_days),2) AS avg_delay_days,
    ROUND(AVG(review_score),2) AS avg_review
FROM order_master
GROUP BY customer_state
ORDER BY late_rate_pct DESC;

-- 7. Freight as a percentage of price by product category
SELECT
    COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category,
    COUNT(DISTINCT oi.order_id) AS orders,
    ROUND(SUM(oi.freight_value) / NULLIF(SUM(oi.price),0) * 100, 2) AS freight_pct_of_price,
    ROUND(AVG(oi.freight_value),2) AS avg_freight
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
LEFT JOIN product_category_translation t ON t.product_category_name = p.product_category_name
GROUP BY COALESCE(t.product_category_name_english, p.product_category_name, 'unknown')
ORDER BY freight_pct_of_price DESC;

-- 8. First-order seller exposure for the intervention simulation.
WITH ranked AS (
    SELECT
        som.*,
        ROW_NUMBER() OVER (
            PARTITION BY som.customer_unique_id
            ORDER BY som.order_purchase_timestamp, som.order_id
        ) AS customer_order_rank,
        COUNT(DISTINCT som.seller_id) OVER (PARTITION BY som.order_id) AS sellers_in_order
    FROM seller_order_master som
)
SELECT
    seller_id,
    COUNT(*) AS first_order_seller_events,
    SUM(late_order) AS late_first_order_seller_events,
    ROUND(100.0 * SUM(late_order)/NULLIF(COUNT(*),0),2) AS first_order_late_rate_pct
FROM ranked
WHERE customer_order_rank = 1
GROUP BY seller_id
ORDER BY first_order_late_rate_pct DESC;
