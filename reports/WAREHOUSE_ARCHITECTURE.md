# 交易所业务分析数仓架构与 BI 同步核对报告 (`WAREHOUSE_ARCHITECTURE.md` — Phase 2 验收修复版)

## 1. 端到端数据流与分层映射（ODS → DWD → DWS → ADS → BI）

```mermaid
flowchart LR
    A["Hyperliquid Official API\n(meta / spotMeta / leaderboard / recentTrades /\nuserFillsByTime / userFunding / Ledger / Candles)"] --> B["Raw Archive + Parquet ODS\n(data/raw/raw_api/*.json.gz & data/parquet/*.parquet)"]
    B --> C["DuckDB ODS (raw.*)\n8 原始表 (幂等全量加载)"]
    C --> D["dbt Staging (main_staging)\n7 视图: 类型标准化 / 报价币种映射 / 幂等去重"]
    D --> E["dbt Intermediate DWD (main_intermediate)\n4 事实表 + 3 维度表 + 6 态覆盖率 + EOD 估值"]
    E --> F["dbt Intermediate DWS (main_intermediate)\n5 日级/生命周期汇总表 (分子分母对齐)"]
    F --> G["dbt Marts ADS (main_marts)\n6 业务数据集市 (双口径/账户级留存/PIT分层/费率/异动/DQ)"]
    G --> H["BI Sync Layer (CSV/Parquet + PG DDL + sync_marts_to_postgres.py)\nPostgreSQL 16 + Metabase (Docker Compose)"]
```

## 2. BI 同步验证结果（诚实披露本机环境限制）
- **实库 PostgreSQL 状态**：`BLOCKED_NO_LOCAL_POSTGRES_OR_DOCKER`
- **环境核查**：`docker_installed = False`，`psql_installed = False`，`postgres_5432_reachable = False`。
- **诚实说明**：本机未安装 Docker 与 PostgreSQL，因此未能实际启动 PostgreSQL 服务端完成远程表导入；但已完成 6 张 ADS 集市表 DuckDB -> CSV/Parquet 导出、PostgreSQL DDL/COPY 脚本生成、以及行数/关键金额汇总/NULL 保留率三方一致核对（全部 PASS）。安装 Docker 后执行 `docker compose up -d postgres` 与 `psql -f data/bi_export/02_load_marts_copy.sql` 即可一键完成实库导入。

### 6 张 ADS 集市表行数、关键金额汇总与 NULL 保留核对（DuckDB ↔ Parquet ↔ CSV）

| mart_table | rows_src_pq_csv | checked_sum_col | sum_value | sum_diff_max | checked_null_col | null_count_preserved | csv_parquet_parity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ads_trading_overview | 181 | notional_usd | 3,677,292,296.35 | 0.0000 | effective_protocol_net_fee_bps | 0 | PASS |
| ads_account_retention | 322 | eligible_cohort_size | 1,844.00 | 0.0000 | retention_rate | 22 | PASS |
| ads_account_segmentation | 1400 | pit_notional_30d_usd | 4,855,514,049.51 | 0.0000 | pit_recency_days | 614 | PASS |
| ads_fee_analysis | 1956 | protocol_net_fee_usd_known | 897,516.61 | 0.0000 | effective_protocol_net_fee_bps | 153 | PASS |
| ads_anomaly_monitoring | 179 | notional_usd | 3,471,721,457.32 | 0.0000 | notional_zscore_14d | 7 | PASS |
| ads_data_quality | 5 | total_notional_usd | 3,677,292,296.35 | 0.0000 | avg_eff_span_days | 0 | PASS |
