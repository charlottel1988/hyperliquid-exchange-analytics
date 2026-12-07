# Weekly Business Review (WBR) — Week of `2026-11-23`

- **周期完整性校验**：两周均为完整 7 天 UTC 自然周，支持直接 WoW 环比。（本周 `7` 天完整日 vs 上周 `7` 天完整日）。
- **异常预警汇总**：本周固定完整样本触发 `1` 个异常日，覆盖敏感型异常（`coverage-sensitive`）触发 `0` 个。

## 1. 周度核心 KPI 与周环比 (WoW)

| KPI | Current_Week | Prev_Week | WoW |
| --- | --- | --- | --- |
| All Observed Weekly Notional ($) | $150,207,765.67 | $206,629,202.21 | -27.31% |
| Fixed Complete Panel Weekly Notional ($) | $24,241,464.00 | $87,626,161.11 | -72.34% |
| Avg Daily Active Accounts (All / Complete Panel) | 36.3 / 25.6 | 41.9 / 29.7 | -13.94% |
| Protocol Net Fee ($ All / Complete Panel) | $23,024.20 / $8,195.32 | $50,959.67 / $22,767.31 | -64.00% |
| Builder Fee ($ All Observed) | $727.90 | $8,017.21 | -90.92% |

## 2. 本周市场结构与分子分母对齐协议净费率

| market_type | trades | fee_rate_eligible_notional_usd | protocol_net_fee_usd | builder_fee_usd | eff_proto_bps |
| --- | --- | --- | --- | --- | --- |
| PERP | 53363 | 125,581,865.88 | 21,220.50 | 145.00 | 1.6900 |
| PERP_HIP3 | 9314 | 22,934,244.06 | 1,147.49 | 582.90 | 0.5000 |
| SPOT | 6116 | 1,686,726.57 | 656.21 | 0.0000 | 3.8900 |

## 3. 数据质量与覆盖状态
- 本周未估值名义金额记录：`0` 笔；未估值手续费记录：`9` 笔。
- 提醒：周环比经营判断优先以 **Fixed Complete Panel** 为基准，避免 10k 截断户覆盖漂移干扰。

## 4. 下周重点运营建议
- 持续监测 `PERP` 与 `PERP_HIP3` 占比切换对协议净 Take Rate 的稀释效应；对近 14 天活跃回落的 `CORE_ACTIVE_TRADER` 开展精准防流失监测。
