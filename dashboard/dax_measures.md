# Core DAX measures

Assume the main table is `FactOrders` and `FactOrders[revenue]` already uses payment value with a gross-value fallback.

```DAX
Total Orders = DISTINCTCOUNT(FactOrders[order_id])

Late Orders =
CALCULATE(
    [Total Orders],
    FactOrders[late_order] = 1
)

On-Time Orders =
CALCULATE(
    [Total Orders],
    FactOrders[late_order] = 0
)

Late % =
DIVIDE([Late Orders], [Total Orders])

On-Time % =
DIVIDE([On-Time Orders], [Total Orders])

Revenue = SUM(FactOrders[revenue])

AOV = DIVIDE([Revenue], [Total Orders])

Avg Review = AVERAGE(FactOrders[review_score])

Avg Delay (Days) = AVERAGE(FactOrders[delay_days])

Late Revenue =
CALCULATE(
    [Revenue],
    FactOrders[late_order] = 1
)
```

## Retention measures

For the fixed-window retention summary exported from Python/SQL, load it as a small table called `RetentionSummary`:

```DAX
180d Repeat Rate = AVERAGE(RetentionSummary[repeat_rate_180d_pct]) / 100

Repeat Rate Uplift =
VAR OnTimeRate =
    CALCULATE(
        AVERAGE(RetentionSummary[repeat_rate_180d_pct]),
        RetentionSummary[first_delivery] = "On time"
    )
VAR LateRate =
    CALCULATE(
        AVERAGE(RetentionSummary[repeat_rate_180d_pct]),
        RetentionSummary[first_delivery] = "Late"
    )
RETURN DIVIDE(OnTimeRate - LateRate, 100)
```

## Revenue recovery display

Load `revenue_recovery_scenario_summary.csv` and show the three scenarios directly. This keeps the assumption transparent instead of burying the number inside DAX.
