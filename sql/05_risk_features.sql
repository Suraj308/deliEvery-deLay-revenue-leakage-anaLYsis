USE olist_analytics;

DROP VIEW IF EXISTS order_risk_features;

-- Deduplicate geolocation to one row per ZIP prefix before joining.
CREATE VIEW order_risk_features AS
WITH seller_zip AS (
    SELECT geolocation_zip_code_prefix, lat, lng
    FROM geo_zip_mean
),
customer_zip AS (
    SELECT geolocation_zip_code_prefix, lat, lng
    FROM geo_zip_mean
),
product_order AS (
    SELECT
        oi.order_id,
        COUNT(*) AS n_items,
        COUNT(DISTINCT oi.seller_id) AS seller_count,
        SUM(oi.price) AS item_value,
        SUM(oi.freight_value) AS freight_value,
        AVG(oi.price) AS avg_item_price,
        AVG(p.product_weight_g) AS avg_weight_g,
        AVG(p.product_length_cm * p.product_height_cm * p.product_width_cm) AS avg_volume_cm3,
        AVG(CASE WHEN oi.shipping_limit_date IS NOT NULL
                 AND o.order_purchase_timestamp IS NOT NULL
                 THEN TIMESTAMPDIFF(HOUR, o.order_purchase_timestamp, oi.shipping_limit_date) / 24.0
            END) AS promised_shipping_days
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    LEFT JOIN products p ON p.product_id = oi.product_id
    GROUP BY oi.order_id
),
seller_order AS (
    SELECT
        som.*,
        LAG(late_order) OVER (PARTITION BY seller_id ORDER BY order_purchase_timestamp, order_id) AS prior_late_flag,
        ROW_NUMBER() OVER (PARTITION BY seller_id ORDER BY order_purchase_timestamp, order_id) AS seller_order_number,
        SUM(late_order) OVER (
            PARTITION BY seller_id ORDER BY order_purchase_timestamp, order_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_late_count,
        COUNT(*) OVER (
            PARTITION BY seller_id ORDER BY order_purchase_timestamp, order_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_order_count
    FROM seller_order_master som
),
seller_history AS (
    SELECT
        order_id,
        AVG(COALESCE(prior_late_count / NULLIF(prior_order_count,0), 0)) AS avg_prior_seller_late_rate,
        MAX(COALESCE(prior_late_count / NULLIF(prior_order_count,0), 0)) AS max_prior_seller_late_rate,
        MAX(COALESCE(prior_order_count,0)) AS max_prior_seller_orders,
        COUNT(DISTINCT seller_id) AS seller_count
    FROM seller_order
    GROUP BY order_id
),
order_seller_geo AS (
    SELECT
        x.order_id,
        AVG(2 * 6371 * ASIN(SQRT(
            POWER(SIN(RADIANS(sz.lat - cz.lat) / 2), 2) +
            COS(RADIANS(cz.lat)) * COS(RADIANS(sz.lat)) *
            POWER(SIN(RADIANS(sz.lng - cz.lng) / 2), 2)
        ))) AS avg_seller_customer_distance_km,
        MAX(CASE WHEN x.seller_state = x.customer_state THEN 1 ELSE 0 END) AS any_same_state_seller
    FROM seller_order_master x
    LEFT JOIN seller_zip sz ON sz.geolocation_zip_code_prefix = x.seller_zip_code_prefix
    LEFT JOIN customer_zip cz ON cz.geolocation_zip_code_prefix = x.customer_zip_code_prefix
    GROUP BY x.order_id
)
SELECT
    o.order_id,
    o.order_purchase_timestamp,
    c.customer_state,
    o.order_estimated_delivery_date,
    DATEDIFF(o.order_estimated_delivery_date, DATE(o.order_purchase_timestamp)) AS promised_delivery_days,
    po.n_items,
    po.seller_count,
    po.item_value,
    po.freight_value,
    po.avg_item_price,
    po.avg_weight_g,
    po.avg_volume_cm3,
    po.promised_shipping_days,
    geo.avg_seller_customer_distance_km,
    geo.any_same_state_seller,
    sh.avg_prior_seller_late_rate,
    sh.max_prior_seller_late_rate,
    sh.max_prior_seller_orders,
    MONTH(o.order_purchase_timestamp) AS purchase_month,
    DAYOFWEEK(o.order_purchase_timestamp) AS purchase_weekday,
    CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS late_order
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN product_order po ON po.order_id = o.order_id
LEFT JOIN order_seller_geo geo ON geo.order_id = o.order_id
LEFT JOIN seller_history sh ON sh.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_estimated_delivery_date IS NOT NULL;

SELECT * FROM order_risk_features LIMIT 100;
