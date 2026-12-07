# Monthly Performance Review (MPR) — `2026-11`

- **周期完整性校验**：`2026-11`（`30` 天）与上月 `2026-10`（`31` 天）均为完整自然月，支持直接 MoM 环比与 LMDI 拆解。
- **口径统一声明**：成交额、有效成交笔数与 LMDI 三因子拆解直接复用 `src/analysis/metrics_utils.py`，与 `TRADING_PERFORMANCE_REPORT.md` **精确到分 100% 一致**。

## 1. 月度核心 KPI 与月环比 (MoM)

| KPI | Current_Month | Prev_Month | MoM |
| --- | --- | --- | --- |
| All Observed Monthly Notional ($) | $1,295,931,486.49 | $458,977,228.34 | +182.35% |
| Fixed Complete Panel Notional ($) | $269,132,298.54 | $118,425,645.03 | +127.26% |
| Complete Panel Priced Trades (Canonical) | 65,657 | 32,028 | +105.00% |
| Complete Panel Active Accounts | 82 | 60 | +36.67% |
| Protocol Net Fee ($ All / Complete Panel) | $336,268.92 / $83,663.06 | $136,724.75 / $42,787.32 | +95.53% |
| Builder Fee ($ All Observed) | $33,891.50 | $17,136.96 | +97.77% |

## 2. 固定完整样本成交额变化三因子精确 LMDI 拆解

| Factor | Contribution_USD | Share_of_Delta |
| --- | --- | --- |
| Active Accounts Effect | $+57,346,721.69 | 38.05% |
| Trades / Account Effect (Priced Trades) | $+74,435,434.29 | 49.39% |
| Avg Trade Size Effect | $+18,924,497.53 | 12.56% |
| Total Complete Panel ΔVolume (Recon Diff $0.00) | $+150,706,653.51 | 100.00% |

## 3. 数据质量与治理口径提示
- 本月未估值名义金额记录：`2261` 笔（已从 LMDI 有效笔数口径中剔除）；未估值手续费记录：`1121` 笔。
- HIP-3 报价币种保留 `HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN` 推断标记，剔除 HIP-3 敏感性对照见 `FEE_ANALYTICS_REPORT.md`。

## 4. 下月经营复盘与行动重点
- 围绕核心驱动因子（人均成交笔数与核心活跃大户留存）优化 VIP 阶梯费率与 API 稳定性支持；持续跟踪 `PERP_HIP3` Builder Fee 分成对协议综合净费率（bps）的结构性稀释。
