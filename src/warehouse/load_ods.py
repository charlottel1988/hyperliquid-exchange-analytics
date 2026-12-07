"""
将采集落盘的 Parquet ODS 文件幂等载入 DuckDB `raw` Schema
(`exchange-business-analytics/src/warehouse/load_ods.py`)

用法：
  .venv/bin/python src/warehouse/load_ods.py
"""
from __future__ import annotations

import os
import sys

import duckdb

DB_PATH = os.environ.get("ANALYTICS_DB", "data/analytics.duckdb")
PARQUET_DIR = "data/parquet"

TABLES = [
    "raw_accounts",
    "raw_symbols",
    "raw_spot_tokens",
    "raw_trades",
    "raw_funding",
    "raw_transfers",
    "raw_account_coverage",
    "raw_daily_prices",
]


def main() -> int:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = duckdb.connect(DB_PATH)
    con.execute("SET TimeZone = 'UTC'")
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")

    for tbl in TABLES:
        pq = os.path.join(PARQUET_DIR, f"{tbl}.parquet")
        if not os.path.exists(pq):
            raise FileNotFoundError(f"Missing Parquet ODS file: {pq}")
        con.execute(f"CREATE OR REPLACE TABLE raw.{tbl} AS SELECT * FROM read_parquet('{pq}')")
        cnt = con.execute(f"SELECT COUNT(*) FROM raw.{tbl}").fetchone()[0]
        print(f"ODS loaded raw.{tbl:22s}: {cnt:>10,} rows")

    con.close()
    print(f"DuckDB ODS 就绪：{DB_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
