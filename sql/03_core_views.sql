USE olist_analytics;

DROP VIEW IF EXISTS seller_order_master;
DROP VIEW IF EXISTS order_master;
DROP VIEW IF EXISTS geo_zip_mean;
DROP VIEW IF EXISTS order_payment_agg;
DROP VIEW IF EXISTS order_item_agg;
DROP VIEW IF EXISTS order_review_agg;

CREATE VIEW order_item_agg AS
SELECT
    oi.order_id,
    COUNT(*) AS n_items,
    COUNT(DISTINCT oi.seller_id) AS seller_count,
    SUM(oi.price) AS item_value,
    SUM(oi.freight_value) AS freight_value,
    SUM(oi.price + oi.freight_value) AS gross_value,
    AVG(oi.price) AS avg_item_price
FROM order_items oi
GROUP BY oi.order_id;

CREATE VIEW order_payment_agg AS
SELECT
    order_id,
    SUM(payment_value) AS payment_value,
    COUNT(*) AS payment_rows,
    COUNT(DISTINCT payment_type) AS payment_type_count
FROM order_payments
GROUP BY order_id;

CREATE VIEW order_review_agg AS
SELECT
    order_id,
    AVG(review_score) AS review_score,
    COUNT(*) AS review_rows
FROM order_reviews
GROUP BY order_id;

CREATE VIEW geo_zip_mean AS
SELECT
    geolocation_zip_code_prefix,
    AVG(geolocation_lat) AS lat,
    AVG(geolocation_lng) AS lng
FROM geolocation
GROUP BY geolocation_zip_code_prefix;

-- One row per delivered order. No seller_id is assigned at this grain because an order may contain multiple sellers.
CREATE VIEW order_master AS
SELECT
    o.order_id,
    c.customer_unique_id,
    c.customer_state,
    c.customer_zip_code_prefix,
    o.order_purchase_timestamp,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date,
    DATEDIFF(o.order_delivered_customer_date, o.order_estimated_delivery_date) AS delay_days,
    CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS late_order,
    CASE
        WHEN DATEDIFF(o.order_delivered_customer_date, o.order_estimated_delivery_date) <= 0 THEN 'On time'
        WHEN DATEDIFF(o.order_delivered_customer_date, o.order_estimated_delivery_date) <= 3 THEN '1-3 days late'
        ELSE '4+ days late'
    END AS delay_bucket,
    i.n_items,
    i.seller_count,
    i.item_value,
    i.freight_value,
    i.gross_value,
    i.avg_item_price,
    p.payment_value,
    r.review_score
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
LEFT JOIN order_item_agg i ON i.order_id = o.order_id
LEFT JOIN order_payment_agg p ON p.order_id = o.order_id
LEFT JOIN order_review_agg r ON r.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_estimated_delivery_date IS NOT NULL;

-- One row per seller within an order. Use this grain for seller performance and seller historical features.
CREATE VIEW seller_order_master AS
SELECT
    o.order_id,
    c.customer_unique_id,
    c.customer_state,
    c.customer_zip_code_prefix,
    oi.seller_id,
    s.seller_state,
    s.seller_zip_code_prefix,
    o.order_purchase_timestamp,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date,
    DATEDIFF(o.order_delivered_customer_date, o.order_estimated_delivery_date) AS delay_days,
    CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS late_order,
    SUM(oi.price) AS item_value,
    SUM(oi.freight_value) AS freight_value,
    SUM(oi.price + oi.freight_value) AS gross_value,
    COUNT(*) AS n_items
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
JOIN sellers s ON s.seller_id = oi.seller_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_estimated_delivery_date IS NOT NULL
GROUP BY
    o.order_id,
    c.customer_unique_id,
    c.customer_state,
    c.customer_zip_code_prefix,
    oi.seller_id,
    s.seller_state,
    s.seller_zip_code_prefix,
    o.order_purchase_timestamp,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date;
