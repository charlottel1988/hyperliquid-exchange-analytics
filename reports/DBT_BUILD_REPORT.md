# dbt Core 构建与测试独立验收报告 (`DBT_BUILD_REPORT.md` — Phase 2 验收修复版)

- **执行时间**：`2026-12-03 14:58:42 UTC`
- **dbt 版本**：`dbt-core 1.10.23` + `dbt-duckdb 1.10.0` + `duckdb 1.4.5`（独立虚拟环境 `exchange-business-analytics/.venv`）

## 1. 独立验收证据汇总（`dbt build` 与 `dbt test` 分开归档，绝不互相覆盖）

| 执行命令 | 归档 JSON 证据 | 真实执行日志 | 退出码 | 模型成功数 | 测试通过数 | 失败数 | 耗时 (s) |
|---|---|---|---:|---:|---:|---:|---:|
| `dbt build --profiles-dir dbt_project --project-dir dbt_project --threads 1` | `dbt_project/target/build_run_results.json` | `reports/logs/dbt_build.log` | **0** | **25 / 25** | **80 / 80** | 0 | 8.9 |
| `dbt test --profiles-dir dbt_project --project-dir dbt_project --threads 1` | `dbt_project/target/test_run_results.json` | `reports/logs/dbt_test.log` | **0** | — | **80 / 80** | 0 | 3.52 |

## 2. 全部 25 个 dbt 模型真实构建状态（来自 `build_run_results.json`）

| model_name | status | exec_time_s |
| --- | --- | --- |
| stg_account_coverage | success | 0.0900 |
| stg_accounts | success | 0.0440 |
| stg_daily_prices | success | 0.0430 |
| stg_funding | success | 0.0410 |
| stg_symbols | success | 0.0440 |
| stg_trades | success | 0.0450 |
| stg_transfers | success | 0.0470 |
| fact_account_data_coverage | success | 0.0890 |
| fact_funding | success | 0.3090 |
| fact_trades | success | 3.1140 |
| fact_transfers | success | 0.1260 |
| dim_account | success | 0.0890 |
| dim_date | success | 0.0650 |
| dim_symbol | success | 0.0730 |
| dws_account_lifecycle | success | 0.0790 |
| ads_data_quality | success | 0.0810 |
| dws_account_cashflow_daily | success | 0.0620 |
| dws_account_daily | success | 0.1330 |
| dws_account_fee_daily | success | 0.2510 |
| dws_symbol_daily | success | 0.1040 |
| ads_account_retention | success | 0.0570 |
| ads_account_segmentation | success | 0.0640 |
| ads_fee_analysis | success | 0.0620 |
| ads_trading_overview | success | 0.0630 |
| ads_anomaly_monitoring | success | 0.0650 |

## 3. 七项自定义金融与业务核对测试结果（来自 `test_run_results.json`）

| test_name | build_status | failures | exec_time_s |
| --- | --- | --- | --- |
| assert_api_failed_accounts_not_zero_filled | pass | 0 | 0.0230 |
| assert_fee_reconciliation | pass | 0 | 0.0260 |
| assert_funding_reconciliation | pass | 0 | 0.0250 |
| assert_retention_bounds | pass | 0 | 0.0240 |
| assert_segmentation_no_future_leakage | pass | 0 | 0.0220 |
| assert_trade_notional_reconciliation | pass | 0 | 0.0240 |
| assert_unpriced_fees_remain_null | pass | 0 | 0.0240 |
