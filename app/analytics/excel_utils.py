import polars as pl
import pandas as pd
import re

EXCEL_COLUMN_MAP = {
    "cost": "cost",
    "cost_micros": "cost",
    "impr": "impressions",
    "impressions": "impressions",
    "clicks": "clicks",
    "conversions": "conversions",
    "ctr": "ctr",
    "avg cpc": "cpc",
    "average_cpc": "cpc",
    "conv rate": "conversion_rate",
    "cost / conv": "cac",
    "revenue": "revenue",
}

def _clean(col: str) -> str:
    return (
        col.lower()
        .replace(".", "")
        .replace("/", "")
        .replace("\xa0", "")
        .strip()
    )

def normalize_columns(df: pl.DataFrame | pd.DataFrame) -> pl.DataFrame:
    if isinstance(df, pd.DataFrame):
        df = pl.from_pandas(df)

    rename_map = {}

    for col in df.columns:
        cleaned = _clean(col)

        for excel_key, canonical in EXCEL_COLUMN_MAP.items():
            if cleaned == excel_key.replace(" ", ""):
                rename_map[col] = canonical

    return df.rename(rename_map)