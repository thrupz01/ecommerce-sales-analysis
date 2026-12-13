# Data

## `model/` (committed)
Cleaned star-schema tables in Parquet format, built by `src/build_model.py`. The dashboard and notebook read these, so you can run them without downloading anything.

## `raw/` (not committed)
To rebuild the model from scratch:

1. Download the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) from Kaggle
2. Unzip all 9 CSVs into `data/raw/`
3. From the project root, run `python src/build_model.py --csv`. The `--csv` flag also writes CSVs to `data/model/csv/` for Power BI.

Licence: CC BY-NC-SA 4.0 (non-commercial use, attribution, share-alike).
