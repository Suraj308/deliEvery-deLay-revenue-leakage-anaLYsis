"""Seller intervention / repeat-revenue scenario simulation.

Usage:
    python python/revenue_recovery_simulation.py --analysis outputs/dashboard/analysis_bundle.pkl
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/dashboard"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    bundle = pd.read_pickle(args.analysis)
    order_master = bundle["order_master"].copy()
    seller_order = bundle["seller_order_master"].copy()
    retention = bundle["retention_detail"].copy()

    # Repeat-rate uplift from eligible first orders.
    summary = (
        retention.groupby("first_delivery")
        .agg(customers=("customer_unique_id", "count"), repeat_rate=("repeated_180d", "mean"))
        .reset_index()
    )
    on_time_rate = float(summary.loc[summary.first_delivery == "On time", "repeat_rate"].iloc[0]) if (summary.first_delivery == "On time").any() else 0.0
    late_rate = float(summary.loc[summary.first_delivery == "Late", "repeat_rate"].iloc[0]) if (summary.first_delivery == "Late").any() else 0.0
    uplift = max(on_time_rate - late_rate, 0.0)

    repeaters = retention.loc[retention["repeated_180d"] == 1, "revenue_second"].dropna()
    avg_second_order_value = float(repeaters.mean()) if len(repeaters) else 0.0
    total_repeat_revenue = float(repeaters.sum())

    # Eligible seller scorecard.
    seller_kpi = seller_order.groupby("seller_id").agg(
        delivered_orders=("order_id", "nunique"),
        late_rate=("late_order", "mean"),
        revenue=("gross_value", "sum"),
    ).reset_index()
    eligible = seller_kpi.loc[seller_kpi["delivered_orders"] >= 100].copy()
    min_volume_rule = 100
    if eligible.empty:
        # Smoke-test fallback only; on the full Olist data the 100-order rule should be available.
        min_volume_rule = 50
        eligible = seller_kpi.loc[seller_kpi["delivered_orders"] >= 50].copy()
    eligible = eligible.sort_values(["late_rate", "delivered_orders"], ascending=[False, False]).head(10)
    target_sellers = set(eligible["seller_id"])

    # Attribute first-order seller exposure only for single-seller first orders.
    # This avoids pretending one seller caused a multi-seller order's delay.
    order_seller_counts = seller_order.groupby("order_id")["seller_id"].nunique().rename("seller_count_actual")
    so = seller_order.merge(order_seller_counts, on="order_id", how="left")
    # First order per customer using seller-order rows; all rows share the order-level rank.
    first_order_ids = (
        order_master.sort_values(["customer_unique_id", "order_purchase_timestamp", "order_id"])
        .drop_duplicates("customer_unique_id")["order_id"]
    )
    exposure = so.loc[so["order_id"].isin(first_order_ids) & (so["seller_count_actual"] == 1)].copy()
    exposure = exposure.loc[exposure["seller_id"].isin(target_sellers)]

    # Use only first-order exposures that are actually late. The scenario reduces those late events.
    late_first_by_seller = (
        exposure.loc[exposure["late_order"] == 1]
        .groupby("seller_id").size().rename("late_first_order_events")
    )
    eligible = eligible.merge(late_first_by_seller, on="seller_id", how="left").fillna({"late_first_order_events": 0})

    rows = []
    for reduction in (0.25, 0.50, 0.75):
        for _, r in eligible.iterrows():
            prevented = float(r["late_first_order_events"] * reduction)
            incremental_customers = prevented * uplift
            recovered = incremental_customers * avg_second_order_value
            rows.append({
                "scenario_late_rate_reduction_pct": reduction * 100,
                "seller_id": r["seller_id"],
                "seller_late_rate_pct": r["late_rate"] * 100,
                "seller_delivered_orders": int(r["delivered_orders"]),
                "late_first_order_events": float(r["late_first_order_events"]),
                "prevented_late_first_orders": prevented,
                "repeat_rate_uplift_assumption": uplift,
                "avg_second_order_value_assumption": avg_second_order_value,
                "estimated_incremental_repeat_customers": incremental_customers,
                "estimated_recovered_repeat_revenue": recovered,
                "pct_of_observed_repeat_revenue": (100 * recovered / total_repeat_revenue) if total_repeat_revenue else np.nan,
            })

    scenarios = pd.DataFrame(rows)
    scenarios.to_csv(args.output_dir / "revenue_recovery_scenarios.csv", index=False)

    if scenarios.empty:
        print(f"No sellers met the minimum-volume rule (>= {min_volume_rule} delivered orders).")
        print("Run this simulation on the full Olist dataset; the small fixture is only for code validation.")
        return

    total = (
        scenarios.groupby("scenario_late_rate_reduction_pct")
        .agg(
            targeted_sellers=("seller_id", "nunique"),
            prevented_late_first_orders=("prevented_late_first_orders", "sum"),
            estimated_incremental_repeat_customers=("estimated_incremental_repeat_customers", "sum"),
            estimated_recovered_repeat_revenue=("estimated_recovered_repeat_revenue", "sum"),
        )
        .reset_index()
    )
    total["pct_of_observed_repeat_revenue"] = 100 * total["estimated_recovered_repeat_revenue"] / total_repeat_revenue if total_repeat_revenue else np.nan
    total.to_csv(args.output_dir / "revenue_recovery_scenario_summary.csv", index=False)

    print("Retention assumptions")
    print(f"  On-time 180d repeat rate: {on_time_rate:.4%}")
    print(f"  Late 180d repeat rate:    {late_rate:.4%}")
    print(f"  Uplift used:              {uplift:.4%}")
    print(f"  Avg second-order value:   {avg_second_order_value:.2f}")
    print("\nScenario summary")
    print(total.to_string(index=False))


if __name__ == "__main__":
    main()
