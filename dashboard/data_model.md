# Power BI data model

Use a small star schema rather than dropping all nine raw tables directly into visuals.

```text
                         DimDate
                            |
                            |
DimCustomer ---- FactOrders ---- DimSeller
                    |
                    |
                DimProduct
```

## Recommended tables

### FactOrders
One row per delivered order.

Key fields:
- order_id
- customer_unique_id
- purchase_date / purchase_month
- customer_state
- n_items
- seller_count
- item_value
- freight_value
- payment_value / revenue
- delay_days
- late_order
- review_score

### FactSellerOrders
One row per order-seller pair.

Use for seller scorecard pages because one order can contain multiple sellers.

### DimCustomer
- customer_unique_id
- customer_state
- optional RFM fields

### DimSeller
- seller_id
- seller_state

### DimProduct
- product_id
- product_category_name_english

### DimDate
Create a proper contiguous date table and mark it as a date table in Power BI.

## Relationships

- DimDate[Date] → FactOrders[PurchaseDate]
- DimCustomer[customer_unique_id] → FactOrders[customer_unique_id]
- DimSeller[seller_id] → FactSellerOrders[seller_id]

Keep relationship directions single-direction where possible.

## Important grain rule

Do not relate `order_items` and `order_payments` directly into a report visual and then sum revenue. Both tables can contain several rows per order, producing fan-out and overstated revenue. The SQL views aggregate them first.
