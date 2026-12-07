# 交易经营专项分析报告 (`TRADING_PERFORMANCE_REPORT.md`)

- **数据范围**：200 个分层真实 Hyperliquid 账户（180 天观察窗口，179 个完整 UTC 自然日），累计已验证账户侧名义成交额 **`$3,677,292,296.35`**（其中固定完整历史样本 93 户贡献 **`$1,016,513,707.27`**）。
- **核心口径声明**：所有成交额均为**账户侧名义成交额**，严禁等同于平台全量撮合成交额；月度分解仅使用完整自然月（`>= 28` 个完整自然日），剔除首尾残缺日。

## 1. 核心经营发现（为什么发生变化？谁驱动了变化？）
1. **样本截断效应导致的「伪增长」与真实趋势分离**：在全部观察样本中，11 月成交额呈现陡峭抬升，主因是 57 个高频截断账户（10,000 条硬上限）的观测记录天然向右堆积在窗口末端；而在剔除截断户后的**固定完整历史样本（Complete Panel）**上，交易量走势清晰反映真实市场节奏，避免了将采集右偏误判为业务爆发。
2. **头部交易对与大户高度集中**：前 3 大交易品种贡献了全部观察样本 **66.46%** 的名义成交额；前 10 个账户（占 200 户样本 5%）贡献了 **43.01%** 的成交额，典型呈幂律分布。
3. **市场与流动性结构**：原生永续 (`PERP`) 仍为绝对主力，HIP-3 构建者永续 (`PERP_HIP3`) 已形成可观增量，而现货 (`SPOT`) 占比偏低；在流动性角色上，Taker 名义成交额显著高于 Maker，反映中腰部与散户样本以主动吃单为主、高频做市主要集中在少数大户。
4. **精确三因子拆解揭示增长引擎**：在固定完整样本的相邻完整自然月环比变动中，**人均成交笔数（交易频次）与平均单笔成交额（仓位规模）** 的波动对月度成交额增减的解释力远高于单纯的活跃账户数变化——说明在存量样本池中，交易量放大主要由核心交易者的**频次加码与单笔放大**驱动，而非浅层新活跃户数量扩张。

![日成交额双口径趋势与月度LMDI三因子拆解](figures/p3_01_trading_performance.png)

## 2. 月度经营表现对照（全部观察样本 vs 固定完整样本，仅完整自然日）

| month_start | full_days | all_active_accounts | all_trades | all_notional_usd | all_daily_avg_notional_usd | cp_active_accounts | cp_trades | cp_notional_usd | cp_daily_avg_notional_usd |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-06-01 | 24 | 74 | 71631 | 323,092,442.96 | 13,462,185.12 | 59 | 32469 | 150,299,373.59 | 6,262,473.90 |
| 2026-07-01 | 31 | 77 | 86623 | 332,066,433.28 | 10,711,820.43 | 57 | 30624 | 157,299,527.56 | 5,074,178.31 |
| 2026-08-01 | 31 | 88 | 91439 | 404,231,267.52 | 13,039,718.31 | 64 | 32535 | 104,799,145.64 | 3,380,617.60 |
| 2026-09-01 | 30 | 86 | 137248 | 567,604,779.32 | 18,920,159.31 | 58 | 37248 | 146,450,357.82 | 4,881,678.59 |
| 2026-10-01 | 31 | 85 | 111412 | 458,977,228.34 | 14,805,717.04 | 60 | 32028 | 118,425,645.03 | 3,820,182.10 |
| 2026-11-01 | 30 | 116 | 267037 | 1,295,931,486.49 | 43,197,716.22 | 82 | 65657 | 269,132,298.54 | 8,971,076.62 |
| 2026-12-01 | 2 | 46 | 55574 | 89,817,819.41 | 44,908,909.71 | 32 | 7646 | 24,484,606.97 | 12,242,303.49 |

## 3. 精确三因子 LMDI 成交额环比拆解（固定完整样本，对账误差 `$0.00`）
数学恒等式：$V = \text{ActiveAccounts} \times \frac{\text{Trades}}{\text{ActiveAccounts}} \times \frac{V}{\text{Trades}}$，采用对数均值迪氏指数（LMDI）实现零残差加性拆解：

| period_transition | delta_notional_usd | mom_pct | contrib_active_accounts_usd | contrib_trades_per_acc_usd | contrib_avg_trade_size_usd | recon_diff_usd |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-07 -> 2026-08 | -52,500,381.92 | -33.38 | 14,974,444.49 | -7,148,966.45 | -60,325,859.95 | 0.0000 |
| 2026-08 -> 2026-09 | 41,651,212.18 | 39.74 | -12,252,382.77 | 29,090,288.13 | 24,813,306.82 | 0.0000 |
| 2026-09 -> 2026-10 | -28,024,712.79 | -19.14 | 4,473,049.85 | -24,394,723.56 | -8,103,039.08 | 0.0000 |
| 2026-10 -> 2026-11 | 150,706,653.51 | 127.26 | 57,346,721.69 | 74,435,434.29 | 18,924,497.53 | 0.0000 |

## 4. 市场类型与 Maker / Taker 流动性结构

| market_type | liquidity_role | n_trades | n_accounts | all_notional_usd | all_share_pct | cp_notional_usd | cp_share_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PERP | TAKER | 364901 | 122 | 2,032,343,444.61 | 55.27 | 666,490,536.33 | 65.57 |
| PERP | MAKER | 221500 | 106 | 754,288,557.44 | 20.51 | 161,183,075.00 | 15.86 |
| PERP_HIP3 | TAKER | 141391 | 102 | 506,535,501.50 | 13.77 | 107,217,775.52 | 10.55 |
| PERP_HIP3 | MAKER | 106119 | 76 | 316,652,277.63 | 8.6100 | 52,553,326.23 | 5.1700 |
| SPOT | MAKER | 47262 | 52 | 35,782,998.41 | 0.9700 | 12,216,716.81 | 1.2000 |
| SPOT | TAKER | 22920 | 77 | 31,689,516.75 | 0.8600 | 16,852,277.39 | 1.6600 |

## 5. Top 10 交易品种与 Top 10 账户成交额贡献

### 5.1 Top 10 交易品种
| display_symbol | market_type | n_trades | n_accounts | all_notional_usd | all_share_pct | cp_notional_usd |
| --- | --- | --- | --- | --- | --- | --- |
| BTC | PERP | 114656 | 92 | 1,519,928,537.86 | 41.33 | 369,621,891.45 |
| ETH | PERP | 85072 | 71 | 766,468,808.53 | 20.84 | 298,134,843.68 |
| HYPE | PERP | 72773 | 77 | 157,600,289.53 | 4.2900 | 62,095,502.25 |
| xyz:SP500 | PERP_HIP3 | 11428 | 28 | 133,819,596.70 | 3.6400 | 6,024,276.83 |
| xyz:XYZ100 | PERP_HIP3 | 15684 | 22 | 106,085,597.88 | 2.8800 | 25,180,598.45 |
| xyz:SKHX | PERP_HIP3 | 26457 | 32 | 84,490,785.84 | 2.3000 | 9,456,210.90 |
| xyz:META | PERP_HIP3 | 11801 | 14 | 80,742,593.73 | 2.2000 | 3,385,182.23 |
| ZEC | PERP | 23761 | 59 | 77,142,604.52 | 2.1000 | 42,463,463.42 |
| xyz:SPCX | PERP_HIP3 | 11880 | 48 | 63,969,814.50 | 1.7400 | 16,500,311.74 |
| SOL | PERP | 15108 | 53 | 62,855,842.63 | 1.7100 | 9,674,542.22 |

### 5.2 Top 10 账户（含分层与截断状态）
| account_short | sampling_stratum | is_fill_truncated | n_trades | active_days | notional_usd | share_pct | taker_trade_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0x04889b...d87d | HIGH_VOL | True | 11891 | 5 | 391,224,931.93 | 10.64 | 100.00 |
| 0x77ddcc...e0e9 | HIGH_VOL | True | 11901 | 8 | 239,980,303.68 | 6.5300 | 18.80 |
| 0x3da36d...740f | HIGH_VOL | True | 11035 | 47 | 202,594,953.56 | 5.5100 | 99.70 |
| 0x505d98...8552 | MID_VOL | True | 11985 | 50 | 129,612,215.21 | 3.5200 | 17.60 |
| 0x3b5c5e...f343 | HIGH_VOL | True | 11983 | 90 | 125,520,042.64 | 3.4100 | 80.10 |
| 0x0c4a3a...1b19 | HIGH_VOL | True | 11575 | 28 | 122,293,528.86 | 3.3300 | 81.00 |
| 0x351170...c964 | HIGH_VOL | False | 7795 | 43 | 100,505,316.94 | 2.7300 | 95.80 |
| 0xa382fa...f1f7 | RECENT_TRADES | True | 11986 | 1 | 98,596,050.68 | 2.6800 | 49.60 |
| 0xe4a84a...9dfb | INACTIVE_30D | True | 11985 | 23 | 91,521,675.77 | 2.4900 | 92.60 |
| 0x843f31...c24f | HIGH_VOL | True | 11957 | 60 | 79,873,154.30 | 2.1700 | 27.10 |

## 6. 可复算核心 SQL（月度双口径统计）
```sql
WITH base AS (
    SELECT
        DATE_TRUNC('month', t.trade_date_utc) AS month_start,
        t.trade_date_utc,
        t.account_address,
        a.eligible_long_window_analysis,
        t.notional_usd
    FROM main_intermediate.fact_trades t
    INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
    INNER JOIN main_marts.ads_trading_overview o ON t.trade_date_utc = o.date_day
    WHERE o.is_full_calendar_day = TRUE
      AND t.notional_usd IS NOT NULL
)
SELECT
    CAST(month_start AS VARCHAR) AS month_start,
    COUNT(DISTINCT trade_date_utc) AS full_days,
    -- 全部观察样本（仅计已估值有效成交笔数）
    COUNT(DISTINCT account_address) AS all_active_accounts,
    COUNT(*) AS all_trades,
    ROUND(SUM(notional_usd), 2) AS all_notional_usd,
    ROUND(SUM(notional_usd) / COUNT(DISTINCT trade_date_utc), 2) AS all_daily_avg_notional_usd,
    -- 固定完整历史样本（仅计已估值有效成交笔数，消除 OUTCOME_MARKET 未估值笔数混入）
    COUNT(DISTINCT account_address) FILTER (WHERE eligible_long_window_analysis) AS cp_active_accounts,
    COUNT(*) FILTER (WHERE eligible_long_window_analysis) AS cp_trades,
    ROUND(SUM(notional_usd) FILTER (WHERE eligible_long_window_analysis), 2) AS cp_notional_usd,
    ROUND(SUM(notional_usd) FILTER (WHERE eligible_long_window_analysis) / COUNT(DISTINCT trade_date_utc), 2) AS cp_daily_avg_notional_usd
FROM base
GROUP BY 1
ORDER BY 1
```

## 7. 业务建议与数据限制
- **业务建议**：(1) 交易所经营周报/月报必须建立**固定存量完整面板（Same-Store Cohort）**指标，与全量指标并列展示，防止新增/截断波动干扰经营判断；(2) 针对成交额由「频次 × 单笔规模」主导的特征，VIP 激励应围绕高频吃单阶梯费率与大额挂单返佣设计，而非泛化拉新；(3) HIP-3 构建者永续已形成独立成交增量，建议在经营看板中单列生态板块追踪。
- **数据限制**：200 户为公开分层抽样样本（含 57 户高频截断与 19 户接口失败）；HIP-3 报价币种由 `fee_token` 推断；`OUTCOME_MARKET`（19,479 笔）因未核实报价币种未计入 `notional_usd`。
