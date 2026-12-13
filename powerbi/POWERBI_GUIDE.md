# Building the Power BI version of this dashboard

This guide rebuilds the Streamlit dashboard in **Power BI Desktop**, which is free and runs on Windows. It uses the same cleaned star-schema tables, so the numbers will match.

Total time: about 2–3 hours the first time.

---

## 1. Create the CSV files

From the project root (after downloading the raw data, see `data/README.md`):

```bash
python src/build_model.py --csv
```

This writes six CSVs to `data/model/csv/`.

## 2. Load the data

**Home → Get data → Text/CSV**, and load each file:

| Table | Grain (one row per…) | Type |
|---|---|---|
| `fact_sales` | order item | Fact |
| `fact_orders` | order | Fact |
| `dim_date` | day (Jan 2017 – Aug 2018) | Dimension |
| `dim_customer` | customer_id | Dimension |
| `dim_product` | product | Dimension |
| `dim_seller` | seller | Dimension |

In **Transform data (Power Query)**, check the types:
- `order_date` and `date` → **Date**; the other timestamps → Date/Time
- `is_sale` → True/False
- `price`, `freight_value`, `sales_value`, `order_value`, `product_value`, `paid_value` → Fixed decimal number
- `review_score`, `is_late`, `delivery_days`, `days_vs_estimate` → Decimal number (blank where not delivered or not reviewed)

## 3. Build the model (Model view)

Create these relationships, all **one-to-many** with **single** cross-filter direction:

| From (one side) | To (many side) |
|---|---|
| `dim_date[date]` | `fact_sales[order_date]` |
| `dim_date[date]` | `fact_orders[order_date]` |
| `dim_customer[customer_id]` | `fact_sales[customer_id]` |
| `dim_customer[customer_id]` | `fact_orders[customer_id]` |
| `dim_product[product_id]` | `fact_sales[product_id]` |
| `dim_seller[seller_id]` | `fact_sales[seller_id]` |

```
            dim_product   dim_seller
                  \         /
   dim_date ──── fact_sales ──── dim_customer
       \                            /
        └──────── fact_orders ─────┘
```

Do **not** relate the two fact tables directly. They share the date and customer dimensions instead (a "galaxy" schema). Relating them would create ambiguous filter paths.

Then:
- Select `dim_date` → **Table tools → Mark as date table** → column `date`. Time-intelligence functions need this.
- In `dim_date`, sort `month` by `month_num` (**Column tools → Sort by column**).
- In `dim_customer`, set `state_name` to data category **State or Province**. Optionally add a column `country = "Brazil"` so the map places states correctly.
- Hide the ID columns and `is_sale` from report view, so report builders can't drag them into visuals by mistake.

## 4. Measures (DAX)

Create a blank table called `_Measures` (**Home → Enter data**, then delete its column) to keep all the measures in one place.

```DAX
Revenue =
CALCULATE ( SUM ( fact_sales[sales_value] ), fact_sales[is_sale] = TRUE () )

Orders =
CALCULATE ( DISTINCTCOUNT ( fact_sales[order_id] ), fact_sales[is_sale] = TRUE () )

Avg Order Value =
DIVIDE ( [Revenue], [Orders] )

Customers =
CALCULATE ( DISTINCTCOUNT ( fact_orders[customer_unique_id] ), fact_orders[is_sale] = TRUE () )

Revenue LY =
CALCULATE ( [Revenue], SAMEPERIODLASTYEAR ( dim_date[date] ) )

Revenue YoY % =
DIVIDE ( [Revenue] - [Revenue LY], [Revenue LY] )

Freight Share % =
DIVIDE (
    CALCULATE ( SUM ( fact_sales[freight_value] ), fact_sales[is_sale] = TRUE () ),
    [Revenue]
)

Median Delivery Days =
MEDIAN ( fact_orders[delivery_days] )

Late Delivery % =
AVERAGE ( fact_orders[is_late] )          -- blanks (not delivered) are ignored

Avg Review =
CALCULATE ( AVERAGE ( fact_orders[review_score] ), fact_orders[is_sale] = TRUE () )

Bad Review % =
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_orders ), fact_orders[review_score] <= 2, fact_orders[is_sale] = TRUE () ),
    CALCULATE ( COUNTROWS ( fact_orders ), NOT ISBLANK ( fact_orders[review_score] ), fact_orders[is_sale] = TRUE () )
)

Repeat Customer % =
VAR CustomerOrders =
    CALCULATETABLE (
        ADDCOLUMNS (
            VALUES ( fact_orders[customer_unique_id] ),
            "@orders", CALCULATE ( COUNTROWS ( fact_orders ) )
        ),
        fact_orders[is_sale] = TRUE ()
    )
RETURN
    DIVIDE ( COUNTROWS ( FILTER ( CustomerOrders, [@orders] > 1 ) ), COUNTROWS ( CustomerOrders ) )

Instalment Share % =
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_orders ), fact_orders[payment_type] = "credit_card", fact_orders[installments] > 1, fact_orders[is_sale] = TRUE () ),
    CALCULATE ( COUNTROWS ( fact_orders ), fact_orders[payment_type] = "credit_card", fact_orders[is_sale] = TRUE () )
)
```

Format the measures: Revenue and Avg Order Value as currency (R$, 0 decimals); the `%` measures as percentage (1 decimal); Avg Review with 2 decimals.

Add one **calculated column** to `fact_orders` for the delivery-timing chart:

```DAX
Delivery Timing =
VAR d = fact_orders[days_vs_estimate]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( d ), BLANK (),
        d <= -10, "1. 10+ days early",
        d <= -1,  "2. 1–9 days early",
        d = 0,    "3. On the day",
        d <= 7,   "4. 1–7 days late",
        d <= 14,  "5. 8–14 days late",
        "6. 15+ days late"
    )
```

**Check your work.** With no filters, the measures should show: Revenue ≈ R$15.68M, Orders 97,905, Customers 94,703, Avg Order Value ≈ R$160, Late Delivery % ≈ 6.8%, Repeat Customer % ≈ 3.0%.

## 5. Report pages

**Slicers on every page** (use **View → Sync slicers**): `dim_date[year_month]` (between), `dim_customer[region]`, `dim_customer[state_name]`, `dim_product[category]`.

> The category slicer filters `fact_sales` only, because orders are not linked to products. Use it on page 1. Leave it off pages 2–3, or note on those pages that it doesn't apply.

**Page 1 — Sales overview**
- Cards: Revenue, Orders, Customers, Avg Order Value, Revenue YoY %
- Line chart: Revenue by `dim_date[year_month]`
- Bar chart: Top 10 `dim_product[category]` by Revenue (Filters pane → Top N = 10)
- Filled map or bubble map: Revenue by `dim_customer[state_name]`, tooltips with Orders and Avg Order Value

**Page 2 — Delivery & satisfaction**
- Cards: Median Delivery Days, Late Delivery %, Avg Review
- Column chart: Bad Review % by `fact_orders[Delivery Timing]`. Colour late buckets red using conditional formatting.
- Line chart: Late Delivery % by `dim_date[year_month]`
- Table: `dim_customer[region]` with Median Delivery Days, Late Delivery %, Orders

**Page 3 — Customers & payments**
- Cards: Customers, Repeat Customer %, Instalment Share %, Freight Share %
- Donut chart: count of orders by `fact_orders[payment_type]`
- Bar chart: Avg Order Value and average freight by `dim_customer[state]`

**Design tips**
- Use one accent colour (blue), plus red only for bad outcomes such as late deliveries
- Put KPI cards across the top, and keep the same layout on every page
- Add a text box with the data source and the revenue definition

## 6. Publish and share

- Save as `powerbi/olist_sales.pbix` and commit it to the repo (keep it under 100 MB).
- Export screenshots of each page to `images/` and add them to the README.
- Optional: **Publish to web** from the Power BI service gives a public link. It needs a work or school account, and your organisation may have it switched off.
