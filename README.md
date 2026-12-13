# E-commerce Sales Analysis & Dashboard — Olist (Brazil)

End-to-end analysis of about 100,000 orders from Olist, a Brazilian online marketplace: from 9 raw tables to a star-schema data model, an analysis notebook and an interactive dashboard.

![Python](https://img.shields.io/badge/Python-pandas-blue) ![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B) ![Plotly](https://img.shields.io/badge/Plotly-charts-3F4F75) ![Power BI](https://img.shields.io/badge/Power%20BI-guide-F2C811)

**▶ [Open the live dashboard](https://ecommerce-sales-analysis-wfnda8lkg55qvireinme8w.streamlit.app/)**

![Dashboard](images/dashboard_delivery.png)

## Business questions

1. How are sales growing, and is the growth continuing?
2. Which product categories and regions drive revenue?
3. How good is delivery, and how does it affect customer satisfaction?
4. Do customers come back?
5. How do customers pay, and how concentrated are sales among sellers?

## Key findings

| Area | Finding | Recommendation |
|---|---|---|
| **Satisfaction** | Late orders average **2.3★ vs 4.3★** on time; **~80%** of orders 8+ days late get a 1–2★ review | Make delivery promises realistic; track late deliveries as a core KPI |
| **Growth** | Jan–Aug revenue up **2.4x** (2017 → 2018), but flat at R$0.98–1.16M a month throughout 2018 | Look for the next growth lever: new regions, retention |
| **Peaks** | Black Friday 2017 = **6.3x** a normal November day; late deliveries jumped to 12–19% after demand peaks | Add logistics capacity before peak periods |
| **Regions** | Southeast = **65%** of revenue; North and Northeast customers pay **2–3x** the freight and wait about twice as long | Regional warehouses or carrier deals |
| **Retention** | Only **3%** of customers order more than once | Post-purchase offers and a loyalty programme |
| **Payments** | 75% credit card, and **68%** of those split into instalments | Keep instalment options prominent at checkout |
| **Sellers** | Top 10% of sellers = **66%** of revenue | Account management for key sellers |

![Bad reviews by delivery timing](images/reviews_vs_delivery.png)

## Headline KPIs (Jan 2017 – Aug 2018)

| Revenue | Orders | Customers | Avg order value | Median delivery | Late | Avg review |
|---|---|---|---|---|---|---|
| R$15.7M | 97,905 | 94,703 | R$160 | 10.2 days | 6.8% | 4.1★ |

## How it was built

**1. Data model.** [`src/build_model.py`](src/build_model.py) cleans the 9 raw CSVs and builds a star schema:

```
            dim_product   dim_seller
                  \         /
   dim_date ──── fact_sales ──── dim_customer
       \                            /
        └──────── fact_orders ─────┘
```

- `fact_sales`: one row per order item (price, freight); `fact_orders`: one row per order (delivery times, review, payment)
- Data-quality steps:
  - Kept complete months only, Jan 2017 – Aug 2018 (2016 and Sep–Oct 2018 are sparse)
  - Excluded canceled and unavailable orders from revenue
  - Kept the latest review where an order has several
  - Translated the 2 product categories missing from the official translation file, and fixed typos in the English names
  - Counted customers by `customer_unique_id`, because `customer_id` changes with every order and would hide repeat buyers
- Integrity checks run on every build: keys are unique and match across tables, and order-level revenue equals item-level revenue.

**2. Analysis.** [`notebooks/sales_analysis.ipynb`](notebooks/sales_analysis.ipynb) answers the five questions with charts and a summary of recommendations.

**3. Dashboard.** [`app/streamlit_app.py`](app/streamlit_app.py) is an interactive Streamlit + Plotly dashboard with filters for month, region, state and category, across three tabs: Sales, Delivery & satisfaction, and Customers & payments.

**4. Power BI.** [`powerbi/POWERBI_GUIDE.md`](powerbi/POWERBI_GUIDE.md) is a step-by-step guide to rebuilding the dashboard in Power BI Desktop: relationships, DAX measures (YoY growth, repeat-customer rate, bad-review rate…) and page layouts.

## Run it yourself

```bash
git clone https://github.com/thrupz01/ecommerce-sales-analysis.git
cd ecommerce-sales-analysis
pip install -r requirements.txt

streamlit run app/streamlit_app.py      # dashboard (uses the model in data/model/)
```

To rebuild the model from scratch, download the raw data (see [`data/README.md`](data/README.md)), then run `python src/build_model.py --csv`.

### Deploy the dashboard for free

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub
2. **Create app** → repository `thrupz01/ecommerce-sales-analysis`, branch `main`, main file `app/streamlit_app.py`
3. Deploy. The live version is linked at the top of this README

## Project structure

```
ecommerce-sales-analysis/
├── app/streamlit_app.py          # interactive dashboard
├── data/
│   ├── raw/                      # Kaggle CSVs (not committed)
│   └── model/                    # cleaned star-schema tables (parquet)
├── images/                       # charts and dashboard screenshots
├── notebooks/sales_analysis.ipynb
├── powerbi/POWERBI_GUIDE.md      # how to rebuild the dashboard in Power BI
├── src/build_model.py            # cleaning + data model
└── requirements.txt
```

## Data and licence

[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), licensed CC BY-NC-SA 4.0. The cleaned model tables in `data/model/` are derived from it and shared under the same licence, for non-commercial use.

---
**Thrupthi R** · [LinkedIn](http://www.linkedin.com/in/thrupthi-r-3a9b1a258) · [GitHub](https://github.com/thrupz01)
