# Daily Trading Report — `2026-11-14` (UTC)

- **周期完整性校验**：完整 24h UTC 自然日，支持与前一日直接 DoD 环比。
- **异动预警（双口径对照）**：`CONFIRMED_BOTH_PANELS` | **All Observed** 14d Z = `5.31` | **Fixed Complete Panel** 14d Z = `9.61`、MAD Z = `11.52`。

## 1. 核心经营 KPI 与日环比 (DoD)

| KPI | Current | Prev_Day | DoD |
| --- | --- | --- | --- |
| All Observed Notional ($) | $180,849,501.33 | $111,532,420.68 | +62.15% |
| Fixed Complete Panel Notional ($) | $46,033,688.74 | $9,560,477.52 | +381.50% |
| Active Trading Accounts (All / Complete Panel) | 54 / 39 | 46 / 30 | +30.00% |
| Protocol Net Fee ($ All / Complete Panel) | $63,460.20 / $17,904.34 | $38,903.28 / $3,402.18 | +426.26% |
| Effective Protocol Net Fee Rate (bps, aligned) | 3.509 bps | 3.488 bps | — |
| BTC Daily Return | -6.08% | -4.44% | — |

## 2. 异动变动贡献拆分（显式区分 All Observed vs Fixed Complete Panel，前 14 自然日基线）

### 2.1 Fixed Complete Panel（93 户完整历史样本）Top 5 增量贡献品种
| symbol | market_type | base_14d_cal_avg_usd | cur_day_usd | delta_vs_14d_usd |
| --- | --- | --- | --- | --- |
| BTC | PERP | 1,170,376.63 | 17,863,027.81 | 16,692,651.18 |
| ETH | PERP | 3,900,560.50 | 20,331,952.76 | 16,431,392.26 |
| xyz:NVDA | PERP_HIP3 | 140,271.60 | 4,321,229.42 | 4,180,957.82 |
| SUI | PERP | 541.92 | 1,043,173.67 | 1,042,631.76 |
| LINK | PERP | 1,087.63 | 446,350.62 | 445,262.99 |

### 2.2 All Observed（含 57 户 10k 截断样本）Top 5 增量贡献品种
| symbol | market_type | base_14d_cal_avg_usd | cur_day_usd | delta_vs_14d_usd |
| --- | --- | --- | --- | --- |
| BTC | PERP | 14,449,649.70 | 142,776,120.34 | 128,326,470.63 |
| ETH | PERP | 8,185,123.50 | 26,373,764.68 | 18,188,641.19 |
| xyz:NVDA | PERP_HIP3 | 506,441.13 | 4,402,119.29 | 3,895,678.16 |
| xyz:SKHX | PERP_HIP3 | 3,784,108.64 | 0.0000 | -3,784,108.64 |
| SUI | PERP | 544.13 | 1,043,173.67 | 1,042,629.54 |

## 3. 数据质量与异常监控摘要
- 当日未估值名义金额笔数（主要为 `OUTCOME_MARKET`）：`56` 笔；未估值手续费笔数：`9` 笔。
- 说明：上方两组 Top 5 增量表已分别基于固定完整样本与全观察样本计算，防止截断户放量遮蔽完整样本真实结构。

## 4. 当日业务建议
- 优先以 Fixed Complete Panel 增量贡献判断存量盘面异动，再结合 All Observed 核查截断大户同步放量情况；若综合协议净费率承压，需核查 `PERP_HIP3` Builder Fee 占比与 Maker 返佣比例。
