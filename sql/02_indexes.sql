USE olist_analytics;

CREATE INDEX idx_orders_customer_purchase ON orders(customer_id, order_purchase_timestamp);
CREATE INDEX idx_items_order_seller ON order_items(order_id, seller_id);
CREATE INDEX idx_items_seller_order ON order_items(seller_id, order_id);
CREATE INDEX idx_payments_order_value ON order_payments(order_id, payment_value);
CREATE INDEX idx_reviews_order_score ON order_reviews(order_id, review_score);
