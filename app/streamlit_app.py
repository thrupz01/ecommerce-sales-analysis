"""Olist e-commerce sales dashboard.

Run locally from the project root:
    streamlit run app/streamlit_app.py
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

MODEL = Path(__file__).resolve().parents[1] / "data" / "model"
BLUE, RED = "#4C78A8", "#E45756"
TIMING_ORDER = ["10+ days early", "1–9 days early", "On the day", "1–7 days late", "8–14 days late", "15+ days late"]

st.set_page_config(page_title="Olist Sales Dashboard", page_icon="📦", layout="wide")


@st.cache_data
def load():
    orders = pd.read_parquet(MODEL / "fact_orders.parquet")
    items = pd.read_parquet(MODEL / "fact_sales.parquet")
    customers = pd.read_parquet(MODEL / "dim_customer.parquet",
                                columns=["customer_id", "state", "state_name", "region", "lat", "lng"])
    products = pd.read_parquet(MODEL / "dim_product.parquet", columns=["product_id", "category"])

    orders = orders[orders.is_sale].merge(customers, on="customer_id", how="left")
    orders["month"] = orders.order_date.dt.to_period("M").dt.to_timestamp()
    orders["timing"] = pd.cut(orders.days_vs_estimate, [-999, -10, -1, 0, 7, 14, 999], labels=TIMING_ORDER)
    items = (items[items.is_sale].merge(products, on="product_id", how="left")
             .merge(orders[["order_id", "month", "state", "region"]], on="order_id", how="inner"))
    return orders, items


def brl(v):
    return f"R${v/1e6:,.1f}M" if v >= 1e6 else f"R${v/1e3:,.0f}k" if v >= 1e4 else f"R${v:,.0f}"


orders, items = load()

# ---------------- sidebar filters ----------------
st.sidebar.header("Filters")
months = sorted(orders.month.unique())
start, end = st.sidebar.select_slider("Purchase month", options=months, value=(months[0], months[-1]),
                                      format_func=lambda m: pd.Timestamp(m).strftime("%b %Y"))
regions = st.sidebar.multiselect("Region", sorted(orders.region.dropna().unique()))
state_options = sorted(orders[orders.region.isin(regions)].state.unique() if regions else orders.state.unique())
states = st.sidebar.multiselect("State", state_options)
top_cats = items.groupby("category").sales_value.sum().sort_values(ascending=False).index.tolist()
categories = st.sidebar.multiselect("Product category", top_cats)
st.sidebar.caption("Data: Olist Brazilian E-Commerce Public Dataset (Kaggle), Jan 2017 – Aug 2018. "
                   "Revenue = item price + freight, excluding canceled and unavailable orders.")

o = orders[orders.month.between(start, end)]
if regions:
    o = o[o.region.isin(regions)]
if states:
    o = o[o.state.isin(states)]
it = items[items.order_id.isin(o.order_id)]
if categories:
    it = it[it.category.isin(categories)]
    o = o[o.order_id.isin(it.order_id)]

if o.empty:
    st.warning("No orders match these filters.")
    st.stop()

# ---------------- header and KPIs ----------------
st.title("📦 Olist E-commerce Sales Dashboard")
st.caption(f"{pd.Timestamp(start):%b %Y} – {pd.Timestamp(end):%b %Y}"
           + (f" · categories: {', '.join(categories)}" if categories else ""))

delivered = o[o.delivery_days.notna()]
k = st.columns(6)
k[0].metric("Revenue", brl(it.sales_value.sum()))
k[1].metric("Orders", f"{len(o):,}")
k[2].metric("Customers", f"{o.customer_unique_id.nunique():,}")
k[3].metric("Avg order value", f"R${it.sales_value.sum() / len(o):,.0f}")
k[4].metric("Late deliveries", f"{100 * delivered.is_late.mean():.1f}%" if len(delivered) else "–")
k[5].metric("Avg review", f"{o.review_score.mean():.2f} ★")

tab1, tab2, tab3 = st.tabs(["Sales", "Delivery & satisfaction", "Customers & payments"])

# ---------------- tab 1: sales ----------------
with tab1:
    monthly = it.groupby("month").agg(revenue=("sales_value", "sum"), orders=("order_id", "nunique")).reset_index()
    fig = px.line(monthly, x="month", y="revenue", markers=True, title="Monthly revenue",
                  labels={"month": "", "revenue": "Revenue (R$)"}, hover_data={"orders": ":,"})
    fig.update_traces(line_color=BLUE)
    st.plotly_chart(fig, width="stretch")

    c1, c2 = st.columns(2)
    cat = it.groupby("category").sales_value.sum().nlargest(10).sort_values().reset_index()
    fig = px.bar(cat, x="sales_value", y="category", orientation="h", title="Top 10 categories by revenue",
                 labels={"sales_value": "Revenue (R$)", "category": ""})
    fig.update_traces(marker_color=BLUE)
    c1.plotly_chart(fig, width="stretch")

    by_state = (o.groupby(["state", "state_name", "lat", "lng"])
                .agg(revenue=("order_value", "sum"), orders=("order_id", "count"),
                     avg_freight=("freight_value", "mean")).reset_index())
    fig = px.scatter_geo(by_state, lat="lat", lon="lng", size="revenue", color="avg_freight",
                         hover_name="state_name", color_continuous_scale="Reds", size_max=40,
                         hover_data={"revenue": ":,.0f", "orders": ":,", "avg_freight": ":.1f", "lat": False, "lng": False},
                         title="Revenue by state (colour = average freight)", labels={"avg_freight": "Avg freight (R$)"})
    fig.update_geos(fitbounds="locations", showcountries=True, showland=True, landcolor="#F3F3F3")
    fig.update_layout(margin=dict(l=0, r=0, t=40, b=0))
    c2.plotly_chart(fig, width="stretch")

# ---------------- tab 2: delivery ----------------
with tab2:
    if delivered.empty:
        st.info("No delivered orders for these filters.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Median delivery time", f"{delivered.delivery_days.median():.1f} days")
        c2.metric("Delivered late", f"{100 * delivered.is_late.mean():.1f}%")
        late_rev = delivered[delivered.is_late == 1].review_score.mean()
        ontime_rev = delivered[delivered.is_late == 0].review_score.mean()
        c3.metric("Avg review: on time vs late", f"{ontime_rev:.1f} ★ vs {late_rev:.1f} ★")

        c1, c2 = st.columns(2)
        t = (delivered.dropna(subset=["review_score"]).groupby("timing", observed=True)
             .agg(bad=("review_score", lambda x: 100 * (x <= 2).mean()), orders=("order_id", "count"))
             .reindex(TIMING_ORDER).dropna().reset_index())
        t["group"] = t.timing.isin(TIMING_ORDER[3:]).map({True: "Late", False: "Early / on time"})
        fig = px.bar(t, x="timing", y="bad", color="group", color_discrete_map={"Late": RED, "Early / on time": BLUE},
                     title="% of orders with a 1–2 star review, by delivery timing",
                     labels={"timing": "Delivered vs promised date", "bad": "% bad reviews", "group": ""},
                     hover_data={"orders": ":,"}, text=t.bad.round(0).astype(int).astype(str) + "%")
        c1.plotly_chart(fig, width="stretch")

        lm = delivered.groupby("month").is_late.mean().mul(100).reset_index()
        fig = px.line(lm, x="month", y="is_late", markers=True, title="% delivered late, by purchase month",
                      labels={"month": "", "is_late": "% late"})
        fig.update_traces(line_color=RED)
        c2.plotly_chart(fig, width="stretch")

        reg = (delivered.groupby("region").agg(median_days=("delivery_days", "median"),
                                              late_pct=("is_late", lambda x: 100 * x.mean()),
                                              orders=("order_id", "count"))
               .sort_values("median_days").round(1).reset_index())
        st.subheader("Delivery by region")
        st.dataframe(reg, hide_index=True, width="stretch",
                     column_config={"median_days": "Median days", "late_pct": "% late", "orders": "Orders",
                                    "region": "Region"})

# ---------------- tab 3: customers & payments ----------------
with tab3:
    per_cust = o.groupby("customer_unique_id").order_id.count()
    c1, c2, c3 = st.columns(3)
    c1.metric("Repeat customers", f"{100 * (per_cust > 1).mean():.1f}%",
              help="Customers with more than one order in the selected period")
    cc = o[o.payment_type == "credit_card"]
    c2.metric("Credit-card orders in instalments", f"{100 * (cc.installments > 1).mean():.0f}%" if len(cc) else "–")
    c3.metric("Freight share of revenue", f"{100 * o.freight_value.sum() / o.order_value.sum():.1f}%")

    c1, c2 = st.columns(2)
    pay = o.payment_type.str.replace("_", " ").str.capitalize().value_counts().reset_index()
    fig = px.pie(pay, names="payment_type", values="count", hole=0.5, title="Orders by payment method",
                 color_discrete_sequence=px.colors.qualitative.Set2)
    c1.plotly_chart(fig, width="stretch")

    dist = per_cust.clip(upper=4).value_counts().sort_index().reset_index()
    dist["orders"] = dist["order_id"].map({1: "1", 2: "2", 3: "3", 4: "4+"})
    fig = px.bar(dist, x="orders", y="count", title="Customers by number of orders", log_y=True,
                 labels={"orders": "Orders per customer", "count": "Customers (log scale)"})
    fig.update_traces(marker_color=BLUE)
    c2.plotly_chart(fig, width="stretch")
