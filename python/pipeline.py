"""End-to-end Olist analysis pipeline.

This script is intentionally independent of MySQL so the portfolio project can be
run locally after downloading the Olist CSVs. The SQL folder contains the equivalent
MySQL implementation and is the primary evidence for SQL skills.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd


FILES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translation": "product_category_name_translation.csv",
}

DATE_COLS = {
    "orders": [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ],
    "order_items": ["shipping_limit_date"],
    "order_reviews": ["review_creation_date", "review_answer_timestamp"],
}


def load_tables(data_dir: Path) -> Dict[str, pd.DataFrame]:
    tables: Dict[str, pd.DataFrame] = {}
    missing = []
    for key, filename in FILES.items():
        path = data_dir / filename
        if not path.exists():
            missing.append(filename)
            continue
        df = pd.read_csv(path)
        for col in DATE_COLS.get(key, []):
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")
        tables[key] = df
    if missing:
        raise FileNotFoundError(
            "Missing Olist files in {}: {}".format(data_dir, ", ".join(missing))
        )
    return tables


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.asarray, (lat1, lon1, lat2, lon2))
    lat1, lon1, lat2, lon2 = [np.deg2rad(x) for x in (lat1, lon1, lat2, lon2)]
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def clean_reviews(reviews: pd.DataFrame) -> pd.DataFrame:
    r = reviews[["review_id", "order_id", "review_score"]].copy()
    r["review_score"] = pd.to_numeric(r["review_score"], errors="coerce")
    # Multiple reviews can exist for an order. Keep an order-level mean, matching SQL.
    return r.groupby("order_id", as_index=False)["review_score"].mean()


def build_order_master(t: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    orders = t["orders"].copy()
    customers = t["customers"][["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_state"]].copy()
    items = t["order_items"].copy()
    payments = t["order_payments"].copy()
    reviews = clean_reviews(t["order_reviews"])

    items_agg = items.groupby("order_id", as_index=False).agg(
        n_items=("order_item_id", "count"),
        seller_count=("seller_id", "nunique"),
        item_value=("price", "sum"),
        freight_value=("freight_value", "sum"),
        gross_value=("price", lambda s: float(s.sum())),
        avg_item_price=("price", "mean"),
    )
    items_agg["gross_value"] = items_agg["item_value"].fillna(0) + items_agg["freight_value"].fillna(0)

    payments_agg = payments.groupby("order_id", as_index=False).agg(
        payment_value=("payment_value", "sum")
    )

    delivered = orders.loc[
        (orders["order_status"] == "delivered")
        & orders["order_delivered_customer_date"].notna()
        & orders["order_estimated_delivery_date"].notna()
    ].copy()
    delivered = delivered.merge(customers, on="customer_id", how="inner")
    delivered = delivered.merge(items_agg, on="order_id", how="left")
    delivered = delivered.merge(payments_agg, on="order_id", how="left")
    delivered = delivered.merge(reviews, on="order_id", how="left")

    delivered["delay_days"] = (
        delivered["order_delivered_customer_date"].dt.normalize()
        - delivered["order_estimated_delivery_date"].dt.normalize()
    ).dt.days
    delivered["late_order"] = (delivered["delay_days"] > 0).astype(int)
    delivered["delay_bucket"] = pd.cut(
        delivered["delay_days"],
        bins=[-np.inf, 0, 3, np.inf],
        labels=["On time", "1-3 days late", "4+ days late"],
    ).astype(str)
    delivered["revenue"] = delivered["payment_value"].fillna(delivered["gross_value"])
    delivered["purchase_month"] = delivered["order_purchase_timestamp"].dt.to_period("M").astype(str)
    delivered["purchase_date"] = delivered["order_purchase_timestamp"].dt.date
    return delivered


def build_seller_order(t: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    orders = t["orders"].copy()
    customers = t["customers"][["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_state"]]
    items = t["order_items"].copy()
    sellers = t["sellers"].copy()

    df = items.merge(orders, on="order_id", how="inner")
    df = df.merge(customers, on="customer_id", how="inner")
    df = df.merge(sellers, on="seller_id", how="inner")
    df = df.loc[
        (df["order_status"] == "delivered")
        & df["order_delivered_customer_date"].notna()
        & df["order_estimated_delivery_date"].notna()
    ].copy()
    df["delay_days"] = (
        df["order_delivered_customer_date"].dt.normalize()
        - df["order_estimated_delivery_date"].dt.normalize()
    ).dt.days
    df["late_order"] = (df["delay_days"] > 0).astype(int)

    seller_order = df.groupby(
        [
            "order_id", "customer_unique_id", "customer_state", "customer_zip_code_prefix",
            "seller_id", "seller_state", "seller_zip_code_prefix", "order_purchase_timestamp",
            "order_delivered_customer_date", "order_estimated_delivery_date", "delay_days", "late_order",
        ],
        as_index=False,
    ).agg(
        item_value=("price", "sum"),
        freight_value=("freight_value", "sum"),
        n_items=("order_item_id", "count"),
    )
    seller_order["gross_value"] = seller_order["item_value"].fillna(0) + seller_order["freight_value"].fillna(0)
    seller_order = seller_order.sort_values(["seller_id", "order_purchase_timestamp", "order_id"]).reset_index(drop=True)
    seller_order["prior_late_count"] = seller_order.groupby("seller_id")["late_order"].cumsum().shift(1).fillna(0)
    seller_order["prior_order_count"] = seller_order.groupby("seller_id").cumcount()
    seller_order["prior_late_rate"] = seller_order["prior_late_count"] / seller_order["prior_order_count"].replace(0, np.nan)
    seller_order["prior_late_rate"] = seller_order["prior_late_rate"].fillna(0)
    return seller_order


def build_geolocation_features(t: Dict[str, pd.DataFrame], seller_order: pd.DataFrame) -> pd.DataFrame:
    geo = t["geolocation"].copy()
    geo_mean = geo.groupby("geolocation_zip_code_prefix", as_index=False).agg(
        geo_lat=("geolocation_lat", "mean"), geo_lng=("geolocation_lng", "mean")
    )
    x = seller_order[["order_id", "seller_id", "seller_zip_code_prefix", "customer_zip_code_prefix", "seller_state", "customer_state"]].copy()
    x = x.merge(
        geo_mean.rename(columns={"geolocation_zip_code_prefix": "seller_zip_code_prefix", "geo_lat": "seller_lat", "geo_lng": "seller_lng"}),
        on="seller_zip_code_prefix", how="left"
    )
    x = x.merge(
        geo_mean.rename(columns={"geolocation_zip_code_prefix": "customer_zip_code_prefix", "geo_lat": "customer_lat", "geo_lng": "customer_lng"}),
        on="customer_zip_code_prefix", how="left"
    )
    x["distance_km"] = haversine_km(x["seller_lat"], x["seller_lng"], x["customer_lat"], x["customer_lng"])
    x["same_state"] = (x["seller_state"] == x["customer_state"]).astype(int)
    order_geo = x.groupby("order_id", as_index=False).agg(
        avg_seller_customer_distance_km=("distance_km", "mean"),
        max_seller_customer_distance_km=("distance_km", "max"),
        any_same_state_seller=("same_state", "max"),
    )
    return order_geo


def build_risk_features(t: Dict[str, pd.DataFrame], order_master: pd.DataFrame, seller_order: pd.DataFrame) -> pd.DataFrame:
    items = t["order_items"]
    products = t["products"]
    orders = t["orders"]
    product = items.merge(products, on="product_id", how="left")
    product = product.merge(orders[["order_id", "order_purchase_timestamp", "order_estimated_delivery_date"]], on="order_id", how="left")
    product_agg = product.groupby("order_id", as_index=False).agg(
        n_items=("order_item_id", "count"),
        seller_count=("seller_id", "nunique"),
        item_value=("price", "sum"),
        freight_value=("freight_value", "sum"),
        avg_item_price=("price", "mean"),
        avg_weight_g=("product_weight_g", "mean"),
    )
    product["volume_cm3"] = product["product_length_cm"] * product["product_height_cm"] * product["product_width_cm"]
    volume = product.groupby("order_id", as_index=False)["volume_cm3"].mean().rename(columns={"volume_cm3": "avg_volume_cm3"})
    shipping = product.copy()
    shipping["promised_shipping_days_row"] = (shipping["shipping_limit_date"] - shipping["order_purchase_timestamp"]).dt.total_seconds().div(86400)
    shipping = shipping.groupby("order_id", as_index=False)["promised_shipping_days_row"].mean().rename(columns={"promised_shipping_days_row": "promised_shipping_days"})
    product_agg = product_agg.merge(volume, on="order_id", how="left").merge(shipping, on="order_id", how="left")

    # For each order, aggregate historical seller risk over all sellers involved in the order.
    seller_hist = seller_order.groupby("order_id", as_index=False).agg(
        avg_prior_seller_late_rate=("prior_late_rate", "mean"),
        max_prior_seller_late_rate=("prior_late_rate", "max"),
        max_prior_seller_orders=("prior_order_count", "max"),
    )

    risk = order_master[[
        "order_id", "order_purchase_timestamp", "customer_state", "order_estimated_delivery_date", "late_order"
    ]].copy()
    risk = risk.merge(product_agg, on="order_id", how="left")
    risk = risk.merge(seller_hist, on="order_id", how="left")
    geo = build_geolocation_features(t, seller_order)
    risk = risk.merge(geo, on="order_id", how="left")
    risk["promised_delivery_days"] = (
        risk["order_estimated_delivery_date"].dt.normalize() - risk["order_purchase_timestamp"].dt.normalize()
    ).dt.days
    risk["purchase_month"] = risk["order_purchase_timestamp"].dt.month
    risk["purchase_weekday"] = risk["order_purchase_timestamp"].dt.dayofweek
    risk["same_state"] = risk["any_same_state_seller"].fillna(0).astype(int)
    return risk.sort_values("order_purchase_timestamp").reset_index(drop=True)


def analysis_outputs(order_master: pd.DataFrame, seller_order: pd.DataFrame, tables: Dict[str, pd.DataFrame], output_dir: Path) -> dict:
    dash = output_dir / "dashboard"
    dash.mkdir(parents=True, exist_ok=True)

    late_review = (
        order_master.groupby("delay_bucket", observed=False)
        .agg(orders=("order_id", "count"), late_rate=("late_order", "mean"), avg_review=("review_score", "mean"))
        .reset_index()
    )
    late_review["late_rate_pct"] = late_review["late_rate"] * 100
    late_review.to_csv(dash / "late_review.csv", index=False)

    # Fixed 180-day retention window.
    om = order_master.sort_values(["customer_unique_id", "order_purchase_timestamp", "order_id"]).copy()
    om["order_rank"] = om.groupby("customer_unique_id").cumcount() + 1
    data_end = om["order_purchase_timestamp"].max()
    eligible = om.loc[om["order_purchase_timestamp"] <= data_end - pd.Timedelta(days=180)].copy()
    first = eligible.loc[eligible["order_rank"] == 1, ["customer_unique_id", "order_purchase_timestamp", "late_order"]].copy()
    first = first.rename(columns={"order_purchase_timestamp": "order_purchase_timestamp_first"})
    second = om.loc[om["order_rank"] == 2, ["customer_unique_id", "order_purchase_timestamp", "revenue"]].copy()
    second = second.rename(columns={"order_purchase_timestamp": "order_purchase_timestamp_second", "revenue": "revenue_second"})
    retention = first.merge(second, on="customer_unique_id", how="left")
    retention["repeated_180d"] = (
        retention["order_purchase_timestamp_second"].notna()
        & (retention["order_purchase_timestamp_second"] <= retention["order_purchase_timestamp_first"] + pd.Timedelta(days=180))
    ).astype(int)
    retention["first_delivery"] = np.where(retention["late_order"] == 1, "Late", "On time")
    retention.to_csv(dash / "first_order_retention_detail.csv", index=False)
    retention_summary = (
        retention.groupby("first_delivery")
        .agg(customers=("customer_unique_id", "count"), repeaters_180d=("repeated_180d", "sum"), avg_second_order_value=("revenue_second", "mean"))
        .reset_index()
    )
    retention_summary["repeat_rate_180d_pct"] = 100 * retention_summary["repeaters_180d"] / retention_summary["customers"]
    retention_summary.to_csv(dash / "first_order_retention_summary.csv", index=False)

    monthly = (
        order_master.groupby(order_master["order_purchase_timestamp"].dt.to_period("M"))
        .agg(orders=("order_id", "count"), revenue=("revenue", "sum"))
        .reset_index(names="month")
    )
    monthly["aov"] = monthly["revenue"] / monthly["orders"]
    monthly["mom_revenue_growth_pct"] = monthly["revenue"].pct_change() * 100
    monthly["month"] = monthly["month"].astype(str)
    monthly.to_csv(dash / "monthly_kpis.csv", index=False)

    customer_rfm = (
        order_master.groupby("customer_unique_id")
        .agg(last_order=("order_purchase_timestamp", "max"), frequency=("order_id", "count"), monetary=("revenue", "sum"))
        .reset_index()
    )
    as_of = order_master["order_purchase_timestamp"].max()
    customer_rfm["recency_days"] = (as_of - customer_rfm["last_order"]).dt.days
    customer_rfm["r_score"] = pd.qcut(customer_rfm["recency_days"].rank(method="first", ascending=False), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    customer_rfm["f_score"] = pd.qcut(customer_rfm["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    customer_rfm["m_score"] = pd.qcut(customer_rfm["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    customer_rfm["rfm_segment"] = np.select(
        [
            (customer_rfm.r_score >= 4) & (customer_rfm.f_score >= 4) & (customer_rfm.m_score >= 4),
            (customer_rfm.r_score >= 4) & (customer_rfm.f_score >= 3),
            (customer_rfm.r_score >= 4) & (customer_rfm.f_score <= 2),
            (customer_rfm.r_score <= 2) & (customer_rfm.f_score >= 3),
        ],
        ["Champions", "Loyal / Active", "New / Promising", "At Risk"],
        default="Needs Attention",
    )
    customer_rfm.to_csv(dash / "rfm_segments.csv", index=False)

    seller_scorecard = (
        seller_order.groupby("seller_id")
        .agg(delivered_orders=("order_id", "nunique"), late_rate=("late_order", "mean"), avg_delay_days=("delay_days", "mean"), revenue=("gross_value", "sum"))
        .reset_index()
    )
    seller_scorecard = seller_scorecard.loc[seller_scorecard["delivered_orders"] >= 50].copy()
    seller_scorecard["late_rate_pct"] = seller_scorecard["late_rate"] * 100
    seller_scorecard["late_rate_rank"] = seller_scorecard["late_rate"].rank(method="min", ascending=False).astype(int)
    seller_scorecard = seller_scorecard.sort_values(["late_rate_rank", "delivered_orders"], ascending=[True, False])
    seller_scorecard.to_csv(dash / "seller_scorecard.csv", index=False)

    state = (
        order_master.groupby("customer_state")
        .agg(delivered_orders=("order_id", "count"), late_rate=("late_order", "mean"), avg_delay_days=("delay_days", "mean"), avg_review=("review_score", "mean"))
        .reset_index()
    )
    state["late_rate_pct"] = state["late_rate"] * 100
    state.to_csv(dash / "state_performance.csv", index=False)

    # Cohort retention: monthly cohorts, month 0..n.
    cust_month = order_master[["customer_unique_id", "order_purchase_timestamp"]].copy()
    cust_month["order_month"] = cust_month["order_purchase_timestamp"].dt.to_period("M")
    cust_month["cohort_month"] = cust_month.groupby("customer_unique_id")["order_month"].transform("min")
    cust_month["cohort_index"] = (cust_month["order_month"].dt.year - cust_month["cohort_month"].dt.year) * 12 + (cust_month["order_month"].dt.month - cust_month["cohort_month"].dt.month)
    cohort = cust_month.groupby(["cohort_month", "cohort_index"])["customer_unique_id"].nunique().reset_index(name="active_customers")
    cohort_size = cohort.loc[cohort["cohort_index"] == 0, ["cohort_month", "active_customers"]].rename(columns={"active_customers": "cohort_size"})
    cohort = cohort.merge(cohort_size, on="cohort_month", how="left")
    cohort["retention_pct"] = 100 * cohort["active_customers"] / cohort["cohort_size"]
    cohort["cohort_month"] = cohort["cohort_month"].astype(str)
    cohort.to_csv(dash / "cohort_retention.csv", index=False)

    # Category freight analysis.
    items = tables["order_items"].copy()
    products = tables["products"][["product_id", "product_category_name"]].copy()
    translation = tables["translation"].copy()
    category = items.merge(products, on="product_id", how="left").merge(translation, on="product_category_name", how="left")
    category["category"] = category["product_category_name_english"].fillna(category["product_category_name"]).fillna("unknown")
    category_out = category.groupby("category", as_index=False).agg(
        orders=("order_id", "nunique"),
        item_price=("price", "sum"),
        freight_value=("freight_value", "sum"),
        avg_freight=("freight_value", "mean"),
    )
    category_out["freight_pct_of_price"] = 100 * category_out["freight_value"] / category_out["item_price"].replace(0, np.nan)
    category_out.sort_values("freight_pct_of_price", ascending=False).to_csv(dash / "category_freight.csv", index=False)

    return {
        "data_end": str(data_end),
        "n_orders": int(order_master["order_id"].nunique()),
        "n_customers": int(order_master["customer_unique_id"].nunique()),
        "late_rate_pct": float(order_master["late_order"].mean() * 100),
        "revenue": float(order_master["revenue"].sum()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    tables = load_tables(args.data_dir)
    orders = build_order_master(tables)
    seller_orders = build_seller_order(tables)
    risk = build_risk_features(tables, orders, seller_orders)

    risk_out = args.output_dir / "model"
    risk_out.mkdir(parents=True, exist_ok=True)
    risk.to_csv(risk_out / "order_risk_features.csv", index=False)

    stats = analysis_outputs(orders, seller_orders, tables, args.output_dir)
    with open(args.output_dir / "run_summary.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    # Save compact analysis objects for the simulation script.
    analysis_bundle = {
        "order_master": orders,
        "seller_order_master": seller_orders,
        "retention_detail": pd.read_csv(args.output_dir / "dashboard" / "first_order_retention_detail.csv"),
        "retention_summary": pd.read_csv(args.output_dir / "dashboard" / "first_order_retention_summary.csv"),
    }
    # Pickle is local-only and ignored by git; useful to avoid recomputing.
    pd.to_pickle(analysis_bundle, args.output_dir / "dashboard" / "analysis_bundle.pkl")

    print(json.dumps(stats, indent=2))
    print(f"Wrote Power BI CSVs to {args.output_dir / 'dashboard'}")
    print(f"Wrote risk features to {risk_out / 'order_risk_features.csv'}")


if __name__ == "__main__":
    main()
