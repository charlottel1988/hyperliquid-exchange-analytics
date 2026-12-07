# 数据质量、截断覆盖率与金融核算审计报告 (`DATA_QUALITY_REPORT.md` — Phase 2 验收修复版)

- **审计时间**：`2026-12-03 14:58:42 UTC`
- **200 户精细 6 态分布**：`COMPLETE_SUCCESS` `93` | `HARD_CAP_TRUNCATED` `57`（**28.5%**） | `PARTIAL_SUCCESS` `1` | `NO_ACTIVITY` `32` | `API_FAILED` `17`（外加 1 户仅 `ledger` 失败）。
- **有效分析分母门控**：长期分析合格账户 **`125` 户**（要求 fills 分页完整、无截断、无无进展终止且 funding 未失败；其中具备首次观察交易日可进入留存 Cohort 分母的有 **`93` 户**）；短期 7 天分析合格账户 **`134` 户**。
- **双估值覆盖率**：美元名义成交额可靠估值覆盖率 **`97.89%`**（`904,093 / 923,572` 笔；未核实报价币种的 `OUTCOME_MARKET` 等 `19,479` 笔保留原始 `raw_notional_quote`，`notional_usd` 严格保持 `NULL`）；手续费美元估值覆盖率 **`98.09%`**（`905,893 / 923,572` 笔）；**分子分母同时完成美元估值的有效费率样本 `886,634` 笔**。

## 1. 修复前后对照表（`d62e1cc` 基线 vs 本次验收修复）

| 审计项 | 修复前 (`d62e1cc`) | 修复后（本版实测） |
|---|---|---|
| dbt 报告证据 | `dbt test` 覆盖 `run_results.json`，未保留独立 `build` 结果 | 分别归档 `build_run_results.json`（25 模型+全量测试）与 `test_run_results.json` + 真实执行日志与退出码 |
| 150 vs 151 账户差异 | 未拆出 `PARTIAL_SUCCESS`，将 2,000 笔部分拉取混入 `API_FAILED` | 拆出 6 态：`93 COMPLETE + 57 TRUNC + 1 PARTIAL = 151` 精确核对一致 |
| 失败账户行为指标 | `dim_account` / `ads_account_segmentation` 用 `COALESCE(..., 0)` 填零 | 全部 `API_FAILED` 账户行为指标严格保持 `NULL`，并新增 dbt 自定义测试强校验 |
| 市场报价与名义金额 | `OTHER` (`#12271` 等 Outcome 市场) 未核实报价币种即写入 `notional_usd` | 拆出 `OUTCOME_MARKET`，保留 `raw_quote_token`/`raw_notional_quote`，仅核实稳定币报价写入 `notional_usd` |
| 手续费估值与费率口径 | 未区分日终近似估值，且分子分母可能含未定价记录 | 明确 `DIRECT_STABLECOIN` vs `EOD_DAILY_CLOSE_APPROX`，严格在 `is_fee_rate_eligible` 同子集计算用户总费率与协议净费率 |
| 留存分母与残缺自然日 | 使用全局窗口截止日，异动监控未剔除首尾残缺自然日 | 留存按账户级 `requested_end_date` 计算有效分母；经营总览提供双口径并标记 `is_full_calendar_day` |

## 2. 按抽样分层的 6 态覆盖率与双估值覆盖率 (`ads_data_quality`)

| sampling_stratum | accounts_sampled | fills_complete_success | fills_hard_cap_truncated | fills_partial_success | fills_no_activity_180d | fills_api_failed | eligible_long_window_accounts | notional_usd_valuation_coverage_pct | fee_usd_valuation_coverage_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| HIGH_VOL | 20 | 6 | 14 | 0 | 0 | 0 | 6 | 96.56 | 99.95 |
| INACTIVE_30D | 40 | 7 | 4 | 0 | 29 | 0 | 36 | 99.86 | 83.88 |
| LOW_VOL | 60 | 53 | 6 | 0 | 1 | 0 | 54 | 91.71 | 99.75 |
| MID_VOL | 40 | 22 | 18 | 0 | 0 | 0 | 22 | 99.93 | 97.66 |
| RECENT_TRADES | 40 | 5 | 15 | 1 | 2 | 17 | 7 | 100.00 | 100.00 |

## 3. 双样本口径对比（全部观察样本 vs 固定完整样本，`ads_trading_overview`）

| total_calendar_days | full_calendar_days | all_observed_notional_usd | complete_panel_notional_usd | all_observed_user_fee_usd | all_observed_protocol_net_fee_usd | complete_panel_protocol_net_fee_usd |
| --- | --- | --- | --- | --- | --- | --- |
| 181.00 | 179.00 | 3,677,292,296.35 | 1,016,513,707.27 | 1,122,573.84 | 897,516.61 | 315,777.81 |

## 4. 金融核算专项核实（第 3 节全部要求）

### 4.1 市场类型、原始报价币种与双估值明细
- **重要口径区分**：`fact_trades.notional_usd` 为**账户侧成交名义金额（Account-Side Traded Notional）**；若两位抽样账户互为对手方，各自账本均记录一笔成交，与交易所双边撮合后的单边市场成交额（Exchange Matched Volume）存在定义差异。
- **日终估值 vs 历史时点估值区分**：非稳定币现货手续费（如 `HYPE`/`UETH`/`UBTC`/`USOL`/`PURR`）采用 Hyperliquid 官方 `candleSnapshot(1d)` 的 **UTC 日终收盘价近似估值（`EOD_DAILY_CLOSE_APPROX`）**，并非逐笔毫秒级成交瞬间价格；无法匹配官方日线的长尾代币保持 `NULL`。

| market_type | raw_quote_token | notional_valuation_status | fee_valuation_status | n_trades | raw_notional_quote | notional_usd | total_user_fee_usd | builder_fee_usd | protocol_net_fee_usd |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PERP | USDC | VERIFIED_STABLECOIN_QUOTE | DIRECT_STABLECOIN | 586401 | 2,786,632,002.05 | 2,786,632,002.05 | 927,646.23 | 113,821.76 | 813,824.47 |
| PERP_HIP3 | USDC | VERIFIED_STABLECOIN_QUOTE | DIRECT_STABLECOIN | 247401 | 822,757,906.82 | 822,757,906.82 | 165,694.60 | 111,054.61 | 54,639.99 |
| SPOT | USDC | VERIFIED_STABLECOIN_QUOTE | DIRECT_STABLECOIN | 27829 | 34,241,362.45 | 34,241,362.45 | 15,345.31 | 141.61 | 15,203.71 |
| SPOT | USDC | VERIFIED_STABLECOIN_QUOTE | EOD_DAILY_CLOSE_APPROX | 24894 | 30,074,837.58 | 30,074,837.58 | 13,290.66 | 0.0000 | 13,290.66 |
| OUTCOME_MARKET | UNVERIFIED_OUTCOME_USDC | UNVERIFIED_OUTCOME_MARKET_QUOTE | DIRECT_STABLECOIN | 19259 | 914,198.32 | NULL | 566.43 | 39.24 | 527.19 |
| SPOT | USDC | VERIFIED_STABLECOIN_QUOTE | UNPRICED_MISSING_HISTORICAL_PX | 17459 | 3,156,315.13 | 3,156,315.13 | NULL | 0.0000 | NULL |
| OUTCOME_MARKET | UNVERIFIED | UNVERIFIED_OUTCOME_MARKET_QUOTE | UNPRICED_MISSING_HISTORICAL_PX | 220 | 10,262.34 | NULL | NULL | 0.0000 | NULL |
| PERP_HIP3 | USDT0 | VERIFIED_STABLECOIN_QUOTE | DIRECT_STABLECOIN | 87 | 411,210.85 | 411,210.85 | 13.82 | 0.0000 | 13.82 |
| PERP_HIP3 | USDH | VERIFIED_STABLECOIN_QUOTE | DIRECT_STABLECOIN | 22 | 18,661.46 | 18,661.46 | 16.78 | 0.0000 | 16.78 |

### 4.2 `fee` 与 `builderFee` 包含关系及 `closedPnl` 定义实证
- **官方与实测依据**：根据 Hyperliquid Info API 文档（`userFillsByTime`）及本数仓实测统计，`builderFee` 以 `USDC` 计价且**已包含在 `fee` 总额内**；`closedPnl` 为平仓价格变动产生的**不含手续费**实现盈亏（需减去 `fee_usd` 得 `net_closed_pnl_usd`）。

| liquidity_role | n_trades | avg_total_fee_bps | avg_builder_fee_bps | avg_protocol_net_bps |
| --- | --- | --- | --- | --- |
| MAKER | 46216 | 3.1940 | 2.2780 | 0.9160 |
| TAKER | 82422 | 7.6700 | 4.3270 | 3.3430 |

### 4.3 Maker 返佣（负手续费）与外部/内部资金流分类
| liquidity_role | is_maker_rebate | n_trades | sum_fee_usd | sum_notional_usd |
| --- | --- | --- | --- | --- |
| MAKER | False | 288317 | 112,613.65 | 874,433,787.24 |
| MAKER | True | 85040 | -5,249.40 | 230,766,720.74 |
| TAKER | False | 532536 | 1,015,209.59 | 2,568,935,473.23 |

| transfer_category | is_external_flow | n_events | stablecoin_cnt | hist_px_cnt | unpriced_cnt | sum_amount_usd_known | external_net_flow_usd |
| --- | --- | --- | --- | --- | --- | --- | --- |
| INTERNAL_TRANSFER | False | 28771 | 26867 | 1005 | 882 | 822,139,705.14 | 0.0000 |
| EXTERNAL_DEPOSIT | True | 1498 | 1498 | 0 | 0 | 103,753,905.70 | 103,753,905.70 |
| EXTERNAL_WITHDRAWAL | True | 1367 | 1367 | 0 | 0 | 34,770,362.67 | -34,770,362.67 |
| PROTOCOL_OTHER | False | 532 | 451 | 57 | 24 | 41,035,898.90 | 0.0000 |
| LIQUIDATION | False | 5 | 0 | 0 | 0 | 0.0000 | 0.0000 |
