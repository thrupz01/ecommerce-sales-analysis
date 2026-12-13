"""Clean the raw Olist CSVs and build a star-schema data model.

Input : data/raw/*.csv   (download from Kaggle, see data/README.md)
Output: data/model/*.parquet  (used by the Streamlit app and the notebook)
        data/model/csv/*.csv  (same tables, for Power BI) with --csv

Run from the project root:
    python src/build_model.py --csv
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "model"

START, END = "2017-01-01", "2018-08-31"           # complete months only (2016 and Sep-Oct 2018 are sparse)
EXCLUDED_STATUSES = {"canceled", "unavailable"}   # orders that never became sales

STATE_NAMES = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina",
    "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}
REGIONS = {
    "North": ["AC", "AP", "AM", "PA", "RO", "RR", "TO"],
    "Northeast": ["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"],
    "Center-West": ["DF", "GO", "MT", "MS"],
    "Southeast": ["ES", "MG", "RJ", "SP"],
    "South": ["PR", "RS", "SC"],
}
STATE_REGION = {s: r for r, states in REGIONS.items() for s in states}

# The official translation file misses two categories and has a few typos
EXTRA_TRANSLATIONS = {"pc_gamer": "pc_gamer",
                      "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_processors"}
TYPO_FIXES = {"costruction_tools_garden": "construction_tools_garden",
              "costruction_tools_tools": "construction_tools_tools",
              "fashio_female_clothing": "fashion_female_clothing",
              "home_confort": "home_comfort"}


def read(name, **kw):
    return pd.read_csv(RAW / f"olist_{name}_dataset.csv", **kw)


def pretty(category: str) -> str:
    return category.replace("_", " ").capitalize()


def build():
    orders = read("orders", parse_dates=["order_purchase_timestamp", "order_approved_at",
                                         "order_delivered_carrier_date", "order_delivered_customer_date",
                                         "order_estimated_delivery_date"])
    items = read("order_items")
    payments = read("order_payments")
    reviews = read("order_reviews", parse_dates=["review_creation_date", "review_answer_timestamp"])
    customers = read("customers")
    products = read("products")
    sellers = read("sellers")
    geo = read("geolocation")
    translation = pd.read_csv(RAW / "product_category_name_translation.csv")

    # ---------------- dimensions ----------------
    tr = dict(zip(translation.product_category_name, translation.product_category_name_english))
    tr.update(EXTRA_TRANSLATIONS)
    tr = {k: TYPO_FIXES.get(v, v) for k, v in tr.items()}
    dim_product = pd.DataFrame({
        "product_id": products.product_id,
        "category": products.product_category_name.map(tr).fillna("unknown").map(pretty),
        "photos": products.product_photos_qty,
        "weight_g": products.product_weight_g,
    })

    # state centroids for maps (median of zip-code coordinates, Brazil bounding box only)
    g = geo[geo.geolocation_lat.between(-34, 6) & geo.geolocation_lng.between(-74, -34)]
    centroids = g.groupby("geolocation_state")[["geolocation_lat", "geolocation_lng"]].median()

    def add_geo(df, state_col):
        df["state_name"] = df[state_col].map(STATE_NAMES)
        df["region"] = df[state_col].map(STATE_REGION)
        df["lat"] = df[state_col].map(centroids.geolocation_lat)
        df["lng"] = df[state_col].map(centroids.geolocation_lng)
        return df

    dim_customer = add_geo(customers.rename(columns={"customer_city": "city", "customer_state": "state"})
                           [["customer_id", "customer_unique_id", "city", "state"]], "state")
    dim_customer["city"] = dim_customer["city"].str.title()
    dim_seller = add_geo(sellers.rename(columns={"seller_city": "city", "seller_state": "state"})
                         [["seller_id", "city", "state"]], "state")
    dim_seller["city"] = dim_seller["city"].str.title()

    # ---------------- orders fact (one row per order) ----------------
    o = orders[orders.order_purchase_timestamp.between(START, f"{END} 23:59:59")].copy()
    o["order_date"] = o.order_purchase_timestamp.dt.normalize()
    o["is_sale"] = ~o.order_status.isin(EXCLUDED_STATUSES)

    delivered = o.order_status.eq("delivered") & o.order_delivered_customer_date.notna()
    o["delivery_days"] = np.where(delivered,
        (o.order_delivered_customer_date - o.order_purchase_timestamp).dt.total_seconds() / 86400, np.nan)
    o["days_vs_estimate"] = np.where(delivered,
        (o.order_delivered_customer_date.dt.normalize() - o.order_estimated_delivery_date).dt.days, np.nan)
    o["is_late"] = np.where(delivered, (o.days_vs_estimate > 0).astype(float), np.nan)

    item_tot = items.groupby("order_id").agg(items=("order_item_id", "count"), product_value=("price", "sum"),
                                             freight_value=("freight_value", "sum"))
    o = o.join(item_tot, on="order_id")
    o["order_value"] = o.product_value + o.freight_value
    o["is_sale"] &= o["items"].notna()                # a few "created" orders never got any items

    pay = (payments.sort_values("payment_value", ascending=False)
           .groupby("order_id").agg(payment_type=("payment_type", "first"),
                                    installments=("payment_installments", "max"),
                                    paid_value=("payment_value", "sum")))
    o = o.join(pay, on="order_id")

    latest_review = (reviews.sort_values("review_answer_timestamp")
                     .drop_duplicates("order_id", keep="last").set_index("order_id")["review_score"])
    o["review_score"] = o.order_id.map(latest_review)

    # repeat customers: number of the customer's purchase (1 = first order)
    o = o.merge(dim_customer[["customer_id", "customer_unique_id"]], on="customer_id", how="left")
    o = o.sort_values("order_purchase_timestamp")
    o["customer_order_number"] = o.groupby("customer_unique_id").cumcount() + 1

    fact_orders = o[["order_id", "customer_id", "customer_unique_id", "order_status", "is_sale", "order_date",
                     "order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date",
                     "delivery_days", "days_vs_estimate", "is_late", "items", "product_value", "freight_value",
                     "order_value", "payment_type", "installments", "paid_value", "review_score",
                     "customer_order_number"]].reset_index(drop=True)

    # ---------------- sales fact (one row per order item) ----------------
    fact_sales = items.merge(fact_orders[["order_id", "customer_id", "order_date", "order_status", "is_sale"]],
                             on="order_id", how="inner")
    fact_sales = fact_sales[["order_id", "order_item_id", "order_date", "customer_id", "product_id", "seller_id",
                             "order_status", "is_sale", "price", "freight_value"]]
    fact_sales["sales_value"] = fact_sales.price + fact_sales.freight_value

    # ---------------- date dimension ----------------
    dates = pd.date_range(START, END, freq="D")
    dim_date = pd.DataFrame({"date": dates, "year": dates.year, "quarter": "Q" + dates.quarter.astype(str),
                             "month_num": dates.month, "month": dates.strftime("%b"),
                             "year_month": dates.strftime("%Y-%m"), "weekday": dates.strftime("%a"),
                             "weekday_num": dates.weekday + 1})

    tables = {"fact_sales": fact_sales, "fact_orders": fact_orders, "dim_customer": dim_customer,
              "dim_product": dim_product, "dim_seller": dim_seller, "dim_date": dim_date}
    return tables


def checks(t):
    fs, fo = t["fact_sales"], t["fact_orders"]
    assert fs.order_id.isin(fo.order_id).all()
    assert fs.product_id.isin(t["dim_product"].product_id).all()
    assert fs.seller_id.isin(t["dim_seller"].seller_id).all()
    assert fo.customer_id.isin(t["dim_customer"].customer_id).all()
    assert fo.order_id.is_unique and t["dim_product"].product_id.is_unique
    assert t["dim_customer"].customer_id.is_unique and t["dim_seller"].seller_id.is_unique
    assert fo.order_date.between(START, END).all()
    # order-level totals must equal item-level totals
    assert abs(fs.sales_value.sum() - fo.order_value.sum()) < 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", action="store_true", help="also write CSVs for Power BI")
    args = ap.parse_args()

    tables = build()
    checks(tables)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(OUT / f"{name}.parquet", index=False, compression="zstd")
        if args.csv:
            (OUT / "csv").mkdir(exist_ok=True)
            df.to_csv(OUT / "csv" / f"{name}.csv", index=False)
        print(f"{name:13s} {len(df):>7,} rows")
