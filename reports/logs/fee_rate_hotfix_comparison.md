# Fee Rate Consistency Hotfix — 修复前后指标差异对照表

| 统计范围 (`scope`) | 修复前协议净费 (`*_known`, $) | 修复后协议净费 (`fee_rate_eligible_*`, $) | 分子差异 ($) | 修复前净费率 (bps) | 修复后净费率 (bps) | 费率差异 (bps) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All Markets (Incl. HIP-3) | 897,516.61 | 896,989.42 | -527.19 | 2.4428 | 2.4414 | -0.0014 |
| Stratum: HIGH_VOL | 479,663.41 | 479,590.51 | -72.91 | 2.7437 | 2.7433 | -0.0004 |
| Stratum: INACTIVE_30D | 64,616.54 | 64,616.54 | +0.00 | 3.3548 | 3.3548 | +0.0000 |
| Stratum: LOW_VOL | 109,488.06 | 109,033.78 | -454.28 | 3.1281 | 3.1151 | -0.0130 |
| Stratum: MID_VOL | 226,697.18 | 226,697.18 | +0.00 | 2.2325 | 2.2325 | +0.0000 |
| Stratum: RECENT_TRADES | 17,051.41 | 17,051.41 | +0.00 | 0.4635 | 0.4635 | +0.0000 |
| Strict Verified-Quote (Excl. HIP-3) | 842,846.02 | 842,318.84 | -527.19 | 2.9564 | 2.9545 | -0.0018 |

> **差异根因**：修复前 `protocol_net_fee_usd_known` 包含了 19,479 笔 `OUTCOME_MARKET` 已估值手续费（合计 `$527.19`，分布在 `LOW_VOL` `-$454.28` 与 `HIGH_VOL` `-$72.91`），但分母 `fee_rate_eligible_notional_usd` 严格剔除了 `OUTCOME_MARKET`（因其 `notional_usd IS NULL`）。修复后分子分母 100% 来自同一 `is_fee_rate_eligible = TRUE` 成交集合，与 `fact_trades` 直接计算结果误差 `0.0000 bps`。
