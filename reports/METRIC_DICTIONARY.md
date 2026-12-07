# 交易所业务核心指标字典 (`METRIC_DICTIONARY.md` — Phase 2 验收修复版)

| 指标名称 | 业务定义 | 精确 SQL 计算口径 | 数据来源表 | 口径边界与数据限制 |
|---|---|---|---|---|
| 账户侧名义成交额 (`notional_usd`) | 抽样账户已核实稳定币报价成交的账户侧名义美元金额 | `SUM(notional_usd)`（仅 `VERIFIED_STABLECOIN_QUOTE`） | `fact_trades` / `ads_trading_overview` | 区分于交易所单边撮合市场成交额；未核实市场（如 `OUTCOME_MARKET`）保持 `NULL` |
| 固定完整样本成交额 (`complete_panel_notional_usd`) | 仅纳入长期完整历史合格账户的日成交额 | `SUM(notional_usd) FILTER (WHERE eligible_long_window_analysis)` | `ads_trading_overview` | 消除高频截断户右侧集中造成的时间序列失真 |
| 用户总手续费 (`fee_usd`) | 用户实际支付总手续费（含 Builder Fee，扣减 Maker 返佣） | `SUM(fee_usd)`（仅已估值记录） | `fact_trades` / `ads_fee_analysis` | 非稳定币采用 UTC 日终收盘价近似估值（`EOD_DAILY_CLOSE_APPROX`），未估值保持 `NULL` |
| 协议净手续费 (`protocol_net_fee_usd`) | 扣除第三方 Builder 分成后的交易所协议净手续费 | `SUM(fee_usd - builder_fee_usd)` | `fact_trades` / `ads_fee_analysis` | 实证 `fee` 已包含 `builderFee`，严禁相加重复计费 |
| 用户总有效费率 (`effective_user_total_fee_bps`) | 分子分母同样本对齐的用户综合费率（bps） | 事实层：`SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000`；ADS 跨日/市场/分层聚合：`SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000` | `ads_trading_overview` / `ads_fee_analysis` | 禁止用 `user_total_fee_usd_known` 除以部分有效成交额；禁止对日费率求平均；分母为 0 返回 `NULL` |
| 协议净有效费率 (`effective_protocol_net_fee_bps`) | 分子分母同样本对齐的交易所协议净费率（bps） | 事实层：`SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000`；ADS 跨日/市场/分层聚合：`SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000` | `ads_trading_overview` / `ads_fee_analysis` | 分子分母严格来自同一 `is_fee_rate_eligible` 集合，剔除 `OUTCOME_MARKET` 等单侧缺失记录；分母为 0 返回 `NULL` |
| 净资金费现金流 (`net_funding_cashflow_usd`) | 账户多空持仓收付的小时资金费净额 | `SUM(funding_cashflow_usd)` | `fact_funding` | 点对点资金转移，**非交易所手续费收入** |
| 外部资金净流入 (`external_net_flow_usd`) | 账户外部充值减去提现的稳定币净额 | `SUM(external_net_flow_usd)`（仅 `deposit`/`withdraw`） | `fact_transfers` | 严格排除 `send`/`spotTransfer`/`subAccountTransfer` 等内部划转 |
| Cohort 周留存率 (`retention_rate`) | 满足完整 7 天右侧观察期的合格账户在第 N 周仍有交易的比例 | `retained_accounts / eligible_cohort_size`（按账户级 `requested_end_date` 过滤） | `ads_account_retention` | 起点为**首次观察交易周（非注册时间）**；剔除截断户与失败户 |
| 历史时点活跃度 (`pit_active_days_30d`) | 截至 `as_of_date` 前 30 天内当时可知的交易天数 | `COUNT(DISTINCT date_day) FILTER (WHERE date_day > as_of_date - 30d AND date_day <= as_of_date)` | `ads_account_segmentation` | 与 `current_*` 抽样标签物理隔离；`API_FAILED` 保持 `NULL` |
