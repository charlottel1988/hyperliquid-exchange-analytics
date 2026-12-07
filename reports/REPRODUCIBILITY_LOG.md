# Phase 2 可复现运行日志 (`REPRODUCIBILITY_LOG.md` — Phase 2 验收修复版)

- **记录时间**：`2026-12-03 14:58:42 UTC`
- **开发分支**：`feature/exchange-business-analytics`（基于 `d62e1cc` 修复，保留此前提交审计历史）
- **独立虚拟环境**：`exchange-business-analytics/.venv`（依赖锁定文件：`requirements.lock.txt`）

## 1. 一键复现命令（分别保留 build/test 证据与日志）

```bash
cd exchange-business-analytics
# 1) 从本地 200 户原始归档幂等导出 ODS Parquet（不重采全量 200 户）
.venv/bin/python src/ingest/export_from_archive.py
.venv/bin/python src/warehouse/load_ods.py

# 2) 分别执行 dbt build 与 dbt test，独立保存 JSON 与执行日志
.venv/bin/python src/warehouse/run_dbt.py --save-results dbt_project/target/build_run_results.json --log-file reports/logs/dbt_build.log -- build --profiles-dir dbt_project --project-dir dbt_project --threads 1
.venv/bin/python src/warehouse/run_dbt.py --save-results dbt_project/target/test_run_results.json  --log-file reports/logs/dbt_test.log  -- test  --profiles-dir dbt_project --project-dir dbt_project --threads 1

# 3) 导出 6 张 ADS 集市并执行行数/金额/NULL 保留三方核对（及 PostgreSQL 可达性检查）
.venv/bin/python src/bi/export_marts_for_pg.py
.venv/bin/python src/bi/sync_marts_to_postgres.py

# 4) 运行本模块单元测试并重新生成 7 份实测报告
.venv/bin/pytest -v tests/test_phase2_invariants.py
.venv/bin/python src/warehouse/generate_phase2_reports.py
```

## 2. 剩余数据与环境限制（诚实披露）
- **19 户历史采集接口失败**：全量 200 户归档中含 18 户 `fills` 失败（含 1 户 `PARTIAL_SUCCESS`）及 1 户仅 `ledger` 失败；本轮遵守「保留已有归档不重采全量 200 户」原则，已在数仓中严格隔离并保持 `NULL`。
- **10k 成交硬截断**：57/200（28.5%）高频账户触达 Hyperliquid 10,000 条成交上限，长期留存与固定完整样本口径已严格剔除。
- **非稳定币估值**：`EOD_DAILY_CLOSE_APPROX` 使用 UTC 日终收盘价近似估值，非逐笔毫秒级成交价；`OUTCOME_MARKET`（19,479 笔）因官方 `meta` 未提供报价币种元数据，保留 `raw_notional_quote` 且 `notional_usd` 保持 `NULL`。
- **本地 PostgreSQL 服务端**：本机未安装 Docker 与 PostgreSQL，实库 PostgreSQL 导入待安装 Docker/PostgreSQL 后执行 `docker compose up -d postgres` 与 `psql -f data/bi_export/02_load_marts_copy.sql` 完成。
