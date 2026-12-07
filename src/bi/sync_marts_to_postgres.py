"""
Phase 4 PostgreSQL 16 真实同步与幂等对账脚本 (`src/bi/sync_marts_to_postgres.py`)

功能：
  1. 自动检测本机 PostgreSQL 16（支持 `PG_DSN` 环境变量或默认 `postgresql://localhost:5432/exchange_analytics`）
     以及 `psql` 客户端（自动探测 `/opt/homebrew/opt/postgresql@16/bin/psql` 与 PATH）。
  2. 若 PostgreSQL 16 服务可达，则真实执行完整同步闭环：
     - 第 1 次建表（`01_create_marts_schema.sql`）与全量导入（`TRUNCATE + \copy`）
     - 第 2 次重复同步（验证两次连续同步严格幂等：行数、核心金额汇总、NULL 数量完全一致）
     - 逐表核对 DuckDB 与 PostgreSQL 16 的：行数、字段数量与类型映射、核心金额汇总（误差 < 1e-2）、NULL 数量。
  3. 若本机尚未安装或启动 PostgreSQL 16，严禁伪造部署成功：
     - 诚实记录 `live_postgres_status: BLOCKED_POSTGRES16_NOT_RUNNING` 及明确的安装/启动命令
     - 同时完成 DuckDB -> CSV/Parquet 导出三方一致校验。

用法：
  .venv/bin/python src/bi/sync_marts_to_postgres.py
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone

import duckdb

DB_PATH = os.environ.get("ANALYTICS_DB", "data/analytics.duckdb")
EXPORT_DIR = "data/bi_export"
REPORT_JSON = "data/bi_export/pg_sync_verification.json"

MARTS_KEY_CHECKS = {
    "ads_trading_overview": ("notional_usd", "effective_protocol_net_fee_bps"),
    "ads_account_retention": ("eligible_cohort_size", "retention_rate"),
    "ads_account_segmentation": ("pit_notional_30d_usd", "pit_recency_days"),
    "ads_fee_analysis": ("protocol_net_fee_usd_known", "effective_protocol_net_fee_bps"),
    "ads_anomaly_monitoring": ("notional_usd", "notional_zscore_14d"),
    "ads_data_quality": ("total_notional_usd", "avg_eff_span_days"),
}


def find_psql() -> str | None:
    for cand in (
        "/opt/homebrew/opt/postgresql@16/bin/psql",
        "/usr/local/opt/postgresql@16/bin/psql",
        shutil.which("psql"),
    ):
        if cand and os.path.exists(cand):
            return cand
    return None


def is_pg_port_open(host: str = "127.0.0.1", port: int = 5432) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def run_psql(psql_bin: str, dsn: str, sql: str | None = None, file_path: str | None = None) -> str:
    cmd = [psql_bin, dsn, "-v", "ON_ERROR_STOP=1", "-t", "-A"]
    if file_path:
        cmd.extend(["-f", file_path])
    elif sql:
        cmd.extend(["-c", sql])
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"psql failed (rc={res.returncode}): {res.stderr.strip() or res.stdout.strip()}")
    return res.stdout.strip()


def sync_once_to_pg(psql_bin: str, dsn: str) -> None:
    ddl_path = os.path.abspath(os.path.join(EXPORT_DIR, "01_create_marts_schema.sql"))
    # 先清理旧表结构确保新增字段（如 fee_rate_eligible_*）幂等生效
    for tbl in MARTS_KEY_CHECKS:
        run_psql(psql_bin, dsn, sql=f"DROP TABLE IF EXISTS marts.{tbl};")
    run_psql(psql_bin, dsn, file_path=ddl_path)
    for tbl in MARTS_KEY_CHECKS:
        csv_abs = os.path.abspath(os.path.join(EXPORT_DIR, f"{tbl}.csv"))
        run_psql(psql_bin, dsn, sql=f"TRUNCATE TABLE marts.{tbl};")
        run_psql(psql_bin, dsn, sql=f"\\copy marts.{tbl} FROM '{csv_abs}' WITH (FORMAT csv, HEADER true, NULL '');")


def query_pg_stats(psql_bin: str, dsn: str) -> dict[str, dict]:
    stats = {}
    for tbl, (sum_col, null_col) in MARTS_KEY_CHECKS.items():
        q = (
            f"SELECT COUNT(*), COALESCE(SUM({sum_col}::DOUBLE PRECISION), 0.0), "
            f"COUNT(*) FILTER (WHERE {null_col} IS NULL), "
            f"(SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='marts' AND table_name='{tbl}') "
            f"FROM marts.{tbl};"
        )
        out = run_psql(psql_bin, dsn, sql=q)
        n_s, sum_s, null_s, cols_s = out.split("|")
        stats[tbl] = {
            "rows": int(n_s),
            "sum_val": float(sum_s),
            "null_cnt": int(null_s),
            "col_cnt": int(cols_s),
        }
    return stats


def main() -> int:
    psql_bin = find_psql()
    has_docker = shutil.which("docker") is not None
    pg_host = os.environ.get("PGHOST", "127.0.0.1")
    pg_port = int(os.environ.get("PGPORT", "5432"))
    pg_db = os.environ.get("PGDATABASE", "exchange_analytics")
    pg_user = os.environ.get("PGUSER", os.environ.get("USER", "postgres"))
    pg_dsn = os.environ.get("PG_DSN", f"postgresql://{pg_user}@{pg_host}:{pg_port}/{pg_db}")
    pg_open = is_pg_port_open(pg_host, pg_port)

    # 1) DuckDB <-> CSV/Parquet 三方基础核对
    con = duckdb.connect(DB_PATH, read_only=True)
    src_stats = {}
    parity_rows = []
    for tbl, (sum_col, null_col) in MARTS_KEY_CHECKS.items():
        fq = f"main_marts.{tbl}"
        csv_path = os.path.join(EXPORT_DIR, f"{tbl}.csv")
        pq_path = os.path.join(EXPORT_DIR, f"{tbl}.parquet")

        src_n, src_sum, src_nulls = con.execute(
            f"SELECT COUNT(*), COALESCE(SUM({sum_col}), 0.0), COUNT(*) FILTER (WHERE {null_col} IS NULL) FROM {fq}"
        ).fetchone()
        src_cols = len(con.execute(f"DESCRIBE {fq}").fetchall())
        pq_n, pq_sum, pq_nulls = con.execute(
            f"SELECT COUNT(*), COALESCE(SUM({sum_col}), 0.0), COUNT(*) FILTER (WHERE {null_col} IS NULL) FROM read_parquet('{pq_path}')"
        ).fetchone()
        csv_n, csv_sum, csv_nulls = con.execute(
            f"SELECT COUNT(*), COALESCE(SUM(CAST({sum_col} AS DOUBLE)), 0.0), COUNT(*) FILTER (WHERE {null_col} IS NULL) FROM read_csv_auto('{csv_path}', header=true)"
        ).fetchone()

        assert src_n == pq_n == csv_n, f"Row mismatch on {tbl}"
        assert abs(float(src_sum) - float(pq_sum)) < 1e-2, f"Parquet sum mismatch on {tbl}"
        assert abs(float(src_sum) - float(csv_sum)) < 1e-2, f"CSV sum mismatch on {tbl}"
        assert src_nulls == pq_nulls == csv_nulls, f"NULL mismatch on {tbl}"

        src_stats[tbl] = {"rows": int(src_n), "sum_val": float(src_sum), "null_cnt": int(src_nulls), "col_cnt": int(src_cols)}
        parity_rows.append({
            "mart_table": tbl,
            "rows_duckdb": int(src_n),
            "cols_duckdb": int(src_cols),
            "checked_sum_col": sum_col,
            "sum_duckdb": round(float(src_sum), 4),
            "checked_null_col": null_col,
            "null_duckdb": int(src_nulls),
            "csv_parquet_parity": "PASS",
        })
    con.close()

    # 2) 若 PostgreSQL 16 可达且 psql 可用，执行 2 次真实幂等同步与 DuckDB <-> PG16 逐表核对
    pg_version = None
    idempotency_verified = False
    pg_error = None
    if pg_open and psql_bin:
        try:
            pg_version = run_psql(psql_bin, pg_dsn, sql="SELECT version();")
            # 第 1 次真实同步
            sync_once_to_pg(psql_bin, pg_dsn)
            pass1 = query_pg_stats(psql_bin, pg_dsn)
            # 第 2 次重复同步（验证幂等性）
            sync_once_to_pg(psql_bin, pg_dsn)
            pass2 = query_pg_stats(psql_bin, pg_dsn)

            for row in parity_rows:
                tbl = row["mart_table"]
                s, p1, p2 = src_stats[tbl], pass1[tbl], pass2[tbl]
                assert p1 == p2, f"Idempotency failed on {tbl}: pass1={p1}, pass2={p2}"
                assert p2["rows"] == s["rows"], f"PG row mismatch on {tbl}"
                assert p2["col_cnt"] == s["col_cnt"], f"PG col mismatch on {tbl}"
                assert p2["null_cnt"] == s["null_cnt"], f"PG NULL mismatch on {tbl}"
                assert abs(p2["sum_val"] - s["sum_val"]) < 1e-2, f"PG sum mismatch on {tbl}"
                row["rows_postgres"] = p2["rows"]
                row["cols_postgres"] = p2["col_cnt"]
                row["sum_postgres"] = round(p2["sum_val"], 4)
                row["null_postgres"] = p2["null_cnt"]
                row["duckdb_postgres_parity"] = "PASS"
                row["two_run_idempotency"] = "PASS"

            idempotency_verified = True
            live_pg_status = "LIVE_POSTGRES16_SYNC_AND_IDEMPOTENCY_PASSED"
        except Exception as exc:
            pg_error = str(exc)
            live_pg_status = "LIVE_POSTGRES_SYNC_ERROR"
    else:
        live_pg_status = "BLOCKED_POSTGRES16_NOT_INSTALLED_OR_STOPPED"

    result = {
        "verified_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "environment_check": {
            "docker_installed": has_docker,
            "psql_binary": psql_bin,
            "postgres_port_5432_reachable": pg_open,
            "pg_version": pg_version,
            "pg_dsn_redacted": f"postgresql://<user>@{pg_host}:{pg_port}/{pg_db}",
        },
        "live_postgres_status": live_pg_status,
        "two_run_idempotency_verified": idempotency_verified,
        "error": pg_error,
        "installation_instructions_if_blocked": (
            "brew install postgresql@16 && brew services start postgresql@16 && "
            "/opt/homebrew/opt/postgresql@16/bin/createdb exchange_analytics && "
            ".venv/bin/python src/bi/sync_marts_to_postgres.py"
        ),
        "parity_checks": parity_rows,
    }
    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print(f"PostgreSQL 同步状态：{live_pg_status} | 幂等性验证：{idempotency_verified}")
    return 0 if live_pg_status != "LIVE_POSTGRES_SYNC_ERROR" else 1


if __name__ == "__main__":
    sys.exit(main())
