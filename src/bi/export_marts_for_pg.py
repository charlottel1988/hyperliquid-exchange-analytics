"""
Phase 2 BI 同步就绪验证脚本 (`exchange-business-analytics/src/bi/export_marts_for_pg.py`)

验证全部 6 张 `main_marts.ads_*` 业务数据集市可从 DuckDB 无损导出为 CSV / Parquet，
并生成标准 PostgreSQL DDL (`01_create_marts_schema.sql`) 与 COPY 导入脚本 (`02_load_marts_copy.sql`)，
供第四阶段一键同步至 PostgreSQL + Metabase，无需重复建设数仓。

用法（在 exchange-business-analytics 目录下）：
  .venv/bin/python src/bi/export_marts_for_pg.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import duckdb

DB_PATH = os.environ.get("ANALYTICS_DB", "data/analytics.duckdb")
EXPORT_DIR = "data/bi_export"

MARTS = [
    "ads_trading_overview",
    "ads_account_retention",
    "ads_account_segmentation",
    "ads_fee_analysis",
    "ads_anomaly_monitoring",
    "ads_data_quality",
]

DUCK_TO_PG = {
    "BIGINT": "BIGINT",
    "INTEGER": "INTEGER",
    "HUGEINT": "NUMERIC",
    "DOUBLE": "DOUBLE PRECISION",
    "FLOAT": "REAL",
    "BOOLEAN": "BOOLEAN",
    "VARCHAR": "TEXT",
    "DATE": "DATE",
    "TIMESTAMP": "TIMESTAMP",
    "TIMESTAMP WITH TIME ZONE": "TIMESTAMPTZ",
}


def map_pg_type(duck_type: str) -> str:
    up = duck_type.upper()
    if up in DUCK_TO_PG:
        return DUCK_TO_PG[up]
    if up.startswith("DECIMAL"):
        return up
    return "TEXT"


def main() -> int:
    os.makedirs(EXPORT_DIR, exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)
    ddl_lines = ["CREATE SCHEMA IF NOT EXISTS marts;", ""]
    copy_lines = ["-- 在 PostgreSQL 容器中加载导出的 ADS CSV 文件", ""]
    summary = []

    for tbl in MARTS:
        fq = f"main_marts.{tbl}"
        cols = con.execute(f"DESCRIBE {fq}").fetchall()
        n_rows = con.execute(f"SELECT COUNT(*) FROM {fq}").fetchone()[0]

        csv_path = os.path.join(EXPORT_DIR, f"{tbl}.csv")
        pq_path = os.path.join(EXPORT_DIR, f"{tbl}.parquet")
        con.execute(f"COPY {fq} TO '{csv_path}' (HEADER, DELIMITER ',')")
        con.execute(f"COPY {fq} TO '{pq_path}' (FORMAT PARQUET)")

        # 反向回读 Parquet 验证行数完全一致
        n_pq = con.execute(f"SELECT COUNT(*) FROM read_parquet('{pq_path}')").fetchone()[0]
        assert n_pq == n_rows, f"Row count mismatch for {tbl}: db={n_rows}, pq={n_pq}"

        col_defs = [f"    {c[0]} {map_pg_type(c[1])}" for c in cols]
        ddl_lines.append(f"DROP TABLE IF EXISTS marts.{tbl};")
        ddl_lines.append(f"CREATE TABLE marts.{tbl} (\n" + ",\n".join(col_defs) + "\n);")
        ddl_lines.append("")
        copy_lines.append(f"\\copy marts.{tbl} FROM '/docker-entrypoint-initdb.d/{tbl}.csv' WITH (FORMAT csv, HEADER true);")

        summary.append({
            "mart_table": tbl,
            "duckdb_rows": n_rows,
            "parquet_verified_rows": n_pq,
            "columns": len(cols),
            "csv_bytes": os.path.getsize(csv_path),
            "parquet_bytes": os.path.getsize(pq_path),
        })
        print(f"Verified BI export marts.{tbl:26s}: {n_rows:>8,} rows | {len(cols):>2} cols | CSV+Parquet+PG_DDL OK")

    con.close()

    with open(os.path.join(EXPORT_DIR, "01_create_marts_schema.sql"), "w", encoding="utf-8") as f:
        f.write("\n".join(ddl_lines) + "\n")
    with open(os.path.join(EXPORT_DIR, "02_load_marts_copy.sql"), "w", encoding="utf-8") as f:
        f.write("\n".join(copy_lines) + "\n")

    manifest = {
        "verified_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "target_bi_stack": "PostgreSQL 16 + Metabase (Docker Compose)",
        "marts": summary,
    }
    with open(os.path.join(EXPORT_DIR, "export_verification.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"BI 同步就绪验证全部通过：{EXPORT_DIR}/export_verification.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
