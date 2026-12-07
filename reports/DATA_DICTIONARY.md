# 交易所业务分析数仓数据字典 (`DATA_DICTIONARY.md` — Phase 2 验收修复版)

数仓位于 DuckDB (`data/analytics.duckdb`)，通过 dbt Core 严格映射 **ODS (`raw`) → DWD (`main_staging` + `fact_*`/`dim_*`) → DWS (`dws_*`) → ADS (`main_marts.ads_*`)**。

## 1. 全量物理表与实测行数清单

| table_schema | table_name | table_type | row_count |
| --- | --- | --- | --- |
| raw | raw_account_coverage | BASE TABLE | 200 |
| raw | raw_accounts | BASE TABLE | 200 |
| raw | raw_daily_prices | BASE TABLE | 1504 |
| raw | raw_funding | BASE TABLE | 111903 |
| raw | raw_spot_tokens | BASE TABLE | 360 |
| raw | raw_symbols | BASE TABLE | 235 |
| raw | raw_trades | BASE TABLE | 923572 |
| raw | raw_transfers | BASE TABLE | 32173 |
| main_staging | stg_account_coverage | VIEW | 200 |
| main_staging | stg_accounts | VIEW | 200 |
| main_staging | stg_daily_prices | VIEW | 1504 |
| main_staging | stg_funding | VIEW | 111903 |
| main_staging | stg_symbols | VIEW | 595 |
| main_staging | stg_trades | VIEW | 923572 |
| main_staging | stg_transfers | VIEW | 32173 |
| main_intermediate | dim_account | BASE TABLE | 200 |
| main_intermediate | dim_date | BASE TABLE | 181 |
| main_intermediate | dim_symbol | BASE TABLE | 2120 |
| main_intermediate | dws_account_cashflow_daily | BASE TABLE | 5026 |
| main_intermediate | dws_account_daily | BASE TABLE | 13783 |
| main_intermediate | dws_account_fee_daily | BASE TABLE | 8623 |
| main_intermediate | dws_account_lifecycle | BASE TABLE | 200 |
| main_intermediate | dws_symbol_daily | BASE TABLE | 12057 |
| main_intermediate | fact_account_data_coverage | BASE TABLE | 200 |
| main_intermediate | fact_funding | BASE TABLE | 111903 |
| main_intermediate | fact_trades | BASE TABLE | 923572 |
| main_intermediate | fact_transfers | BASE TABLE | 32173 |
| main_marts | ads_account_retention | BASE TABLE | 322 |
| main_marts | ads_account_segmentation | BASE TABLE | 1400 |
| main_marts | ads_anomaly_monitoring | BASE TABLE | 179 |
| main_marts | ads_data_quality | BASE TABLE | 5 |
| main_marts | ads_fee_analysis | BASE TABLE | 1956 |
| main_marts | ads_trading_overview | BASE TABLE | 181 |

## 2. 核心模型粒度、主外键与数据限制定义

| 表名 | 层级 | 业务粒度 (Grain) | 主键 (PK) | 关联外键 (FK) | 核心口径与限制说明 |
|---|---|---|---|---|---|
| `fact_trades` | DWD | 1 笔去重账户侧成交 | `trade_pk` | `account_address`, `symbol_key` | 保留 `raw_quote_token`/`raw_notional_quote`；仅核实稳定币报价写 `notional_usd`；区分 `DIRECT_STABLECOIN` 与 `EOD_DAILY_CLOSE_APPROX`；含 `protocol_net_fee_usd` 与 `is_fee_rate_eligible` |
| `fact_funding` | DWD | 1 笔账户小时资金费结算 | `funding_pk` | `account_address` | 多空点对点资金费结算，严禁混入交易所手续费收入 |
| `fact_transfers` | DWD | 1 笔非资金费账本流水 | `transfer_pk` | `account_address` | 严格隔离外部充提 (`deposit`/`withdraw`) 与内部划转/强平/借贷 |
| `fact_account_data_coverage` | DWD | 1 个抽样账户 | `account_address` | `account_address` | 独立记录 fills/funding/ledger 三接口 6 态状态、有效跨度、无进展终止与长/短期分析资格 |
| `dim_account` | DWD | 1 个抽样账户 | `account_address` | — | `API_FAILED` 行为指标保持 `NULL` 不填零；`first_observed_trade_date` 绝非注册时间 |
| `dim_symbol` | DWD | 1 个交易对 | `symbol_key` | — | 覆盖永续（含 56 个下架合约）、现货、HIP-3 及 Outcome 市场 |
| `dim_date` | DWD | 1 个自然日 (UTC) | `date_day` | — | 附带 BTC 日收盘价与日涨跌幅 |
| `dws_account_daily` | DWS | `date_day × account_address` | 复合主键 | `account_address`, `date_day` | 聚合交易、协议净手续费、对齐费率基数、资金费与外部净流入 |
| `dws_symbol_daily` | DWS | `date_day × symbol_key` | 复合主键 | `symbol_key`, `date_day` | 聚合交易对日成交、未估值笔数与协议净手续费 |
| `dws_account_lifecycle` | DWS | 1 个抽样账户 | `account_address` | `account_address` | 按账户级 `requested_end_date` 计算生命周期；`API_FAILED` 保持 `NULL` |
| `dws_account_fee_daily` | DWS | `date_day × account × market × fee_token × val_status` | 复合主键 | `account_address`, `date_day` | 分子分母对齐计算用户总费率与协议净费率 |
| `dws_account_cashflow_daily` | DWS | `date_day × account × category × ledger_type × token` | 复合主键 | `account_address`, `date_day` | 外部净流入与内部流转日汇总 |
| `ads_trading_overview` | ADS | 1 个自然日 (UTC) | `date_day` | `date_day` | 同时输出「全部观察样本」与「固定完整样本」双口径 + `is_full_calendar_day`；暴露 `fee_rate_eligible_notional_usd`、`fee_rate_eligible_total_fee_usd`、`fee_rate_eligible_protocol_net_fee_usd` 供跨日有效费率聚合（共 43 列） |
| `ads_account_retention` | ADS | `cohort_week × week_offset` | 复合主键 | — | 按账户最后完整观察自然日计算有效分母 `eligible_cohort_size`，严格处理右侧截断 |
| `ads_account_segmentation` | ADS | `as_of_date × account_address` | 复合主键 | `account_address` | 严格区分 `pit_*`（历史当时可知）与 `current_*`（当前抽样/覆盖标签），含 30 天闭区间 `rfm_window_start_date`/`rfm_window_end_date`，失败户保持 `NULL` |
| `ads_fee_analysis` | ADS | `date_day × market_type × sampling_stratum` | 复合主键 | `date_day` | 保留全量已估值 `user_total_fee_usd_known`/`protocol_net_fee_usd_known`，同时暴露 `fee_rate_eligible_notional_usd`、`fee_rate_eligible_total_fee_usd`、`fee_rate_eligible_protocol_net_fee_usd` 供 BI 跨维度同集聚合有效费率（共 24 列） |
| `ads_anomaly_monitoring` | ADS | 1 个自然日 (UTC) | `date_day` | `date_day` | 剔除首尾残缺自然日，计算 14 日向后滚动双口径 Z-Score 异动与 Top 贡献币种 |
| `ads_data_quality` | ADS | 1 个抽样分层 | `sampling_stratum` | — | 按分层监控 6 态状态、截断比例与双估值覆盖率 |
