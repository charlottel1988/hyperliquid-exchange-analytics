# 手续费与商业化经营专项分析报告 (`FEE_ANALYTICS_REPORT.md`)

- **核心口径声明**：
  1. 本报告统计的是 200 户分层抽样账户的实测手续费，**严禁等同于 Hyperliquid 平台整体营业收入**。
  2. 经实测核验，Hyperliquid `fee` 字段已包含 `builderFee`，因此本报告严格区分：**用户总手续费 (`fee_usd`)**、**第三方分成 (`builder_fee_usd`)**、**交易所协议净手续费 (`protocol_net_fee_usd = fee_usd - builder_fee_usd`)** 及 **Maker 负手续费返佣 (`maker_rebate_usd`)**。
  3. 所有有效费率（bps）均严格在 `is_fee_rate_eligible = TRUE`（分子 `fee_usd` 与分母 `notional_usd` 同时完成可靠美元估值）的同一子集上计算，消除分子分母样本错配。
  4. **HIP-3 报价币种核实说明**：Hyperliquid `metaAndAssetCtxs` 仅覆盖原生永续 (`PERP`)；HIP-3 构建者永续 (`dex:SYMBOL`) 的报价抵押币种系根据 `fee_token` (`USDC/USDT0/USDH`) 推断并显式标记为 `HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN`，未与原生永续元数据核实口径混为一谈。

## 1. 分市场手续费结构、估值覆盖率与对齐有效费率

| market_type | notional_valuation_status | total_trades | aligned_trades | fee_val_cov_pct | aligned_notional_usd | user_total_fee_usd | protocol_net_fee_usd | builder_fee_usd | maker_rebate_usd | eff_user_fee_bps | eff_protocol_net_bps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PERP | VERIFIED_NATIVE_PERP_USDC | 586401 | 586401 | 100.00 | 2,786,632,002.05 | 927,646.23 | 813,824.47 | 113,821.76 | 5,160.93 | 3.3290 | 2.9200 |
| PERP_HIP3 | HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN | 247510 | 247510 | 100.00 | 823,187,779.13 | 165,725.20 | 54,670.59 | 111,054.61 | 87.52 | 2.0130 | 0.6640 |
| SPOT | VERIFIED_SPOT_META_STABLECOIN | 70182 | 52723 | 75.12 | 64,316,200.03 | 28,635.98 | 28,494.37 | 141.61 | 0.9500 | 4.4520 | 4.4300 |
| OUTCOME_MARKET | UNVERIFIED_OUTCOME_MARKET_QUOTE | 19479 | 0 | 98.87 | — | — | — | — | — | — | — |

### 1.1 剔除 HIP-3 后的敏感性分析（HIP-3 Exclusion Sensitivity Analysis）
> 因 Hyperliquid 官方 `metaAndAssetCtxs` 仅覆盖原生永续 (`PERP`)，HIP-3 报价抵押币种目前保留 `HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN` 推断标记。下表对照剔除 `PERP_HIP3` 前后的核心规模与有效费率，以检验商业化结论的稳健性：

| universe_scope | aligned_trades | aligned_notional_usd | user_total_fee_usd | protocol_net_fee_usd | builder_fee_usd | eff_user_fee_bps | eff_protocol_net_bps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| All Fee-Rate-Eligible (Incl. PERP_HIP3 Inferred) | 886634 | 3,674,135,981.22 | 1,122,007.41 | 896,989.42 | 225,017.99 | 3.0540 | 2.4410 |
| Strict Verified-Quote Only (Excl. PERP_HIP3) | 639124 | 2,850,948,202.08 | 956,282.21 | 842,318.84 | 113,963.37 | 3.3540 | 2.9550 |

## 2. 分抽样层级手续费贡献与协议净费率

| sampling_stratum | active_accounts | aligned_notional_usd | user_total_fee_usd | protocol_net_fee_usd | builder_fee_usd | maker_rebate_usd | eff_protocol_net_bps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HIGH_VOL | 20 | 1,748,209,258.73 | 648,595.58 | 479,590.51 | 169,005.08 | 0.0000 | 2.7430 |
| MID_VOL | 40 | 1,015,439,473.33 | 267,787.94 | 226,697.18 | 41,090.76 | 0.0000 | 2.2330 |
| LOW_VOL | 59 | 350,019,640.19 | 123,955.93 | 109,033.78 | 14,922.15 | 0.0000 | 3.1150 |
| INACTIVE_30D | 11 | 192,610,887.29 | 64,616.54 | 64,616.54 | 0.0000 | 0.0000 | 3.3550 |
| RECENT_TRADES | 21 | 367,856,721.68 | 17,051.41 | 17,051.41 | 0.0000 | 5,249.40 | 0.4640 |

## 3. 账户手续费集中度（Top 1% / Top 5% / Top 10% / Top 20%）

| top_tier | protocol_net_fee_usd | protocol_net_fee_share_pct | user_total_fee_share_pct | notional_share_pct |
| --- | --- | --- | --- | --- |
| Top 1% (2 / 151 accounts) | 206,039.26 | 22.97 | 18.36 | 16.16 |
| Top 5% (8 / 151 accounts) | 415,702.82 | 46.34 | 47.88 | 36.47 |
| Top 10% (15 / 151 accounts) | 557,943.46 | 62.20 | 62.57 | 48.85 |
| Top 20% (30 / 151 accounts) | 736,379.26 | 82.09 | 83.53 | 66.48 |

![账户手续费集中度与月度协议净手续费双因子拆解](figures/p3_04_fee_analytics.png)

## 4. 固定完整样本月度协议净手续费变化拆解（交易量效应 vs 费率结构效应，误差 `$0.00`）
数学恒等式：$\Delta F = (V_1 - V_0) r_0 + V_0 (r_1 - r_0) + (V_1 - V_0)(r_1 - r_0)$

| period_transition | rate_prev_bps | rate_curr_bps | delta_protocol_fee_usd | volume_effect_usd | rate_mix_effect_usd | interaction_usd | recon_diff_usd |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-07 -> 2026-08 | 3.0940 | 2.6790 | -20,598.66 | -16,254.01 | -6,524.36 | 2,179.72 | 0.0000 |
| 2026-08 -> 2026-09 | 2.6790 | 3.1390 | 17,860.21 | 11,136.71 | 4,812.86 | 1,910.64 | 0.0000 |
| 2026-09 -> 2026-10 | 3.1390 | 3.6150 | -3,127.63 | -8,772.01 | 6,977.46 | -1,333.08 | 0.0000 |
| 2026-10 -> 2026-11 | 3.6150 | 3.1090 | 40,877.36 | 54,516.45 | -5,997.38 | -7,641.71 | 0.0000 |

## 5. 核心商业发现、建议与数据限制
- **核心发现**：(1) **Builder Fee 在 HIP-3 生态中占比极高**：在 `PERP_HIP3` 市场中，用户总有效费率与协议净有效费率之间存在巨大剪刀差，大量手续费流向第三方前端/构建者（Builder Fee），而原生 `PERP` 市场的协议留存净费率显著更高；(2) **极度头部集中**：Top 5% 与 Top 10% 账户贡献了绝大多数协议净手续费，说明交易所商业化高度依赖少数大额吃单账户，单个鲸鱼流失即可引发周度收入明显波动；(3) **量价拆解显示交易量效应占主导，但费率结构变化不可忽视**：当高返佣 Maker 或低费率 VIP 成交占比上升时，即使成交量增长，综合协议净费率（bps）也会明显承压。
- **业务建议**：(1) 在交易所财务与经营周报中，必须把「协议净手续费」与「Builder Fee 分成」彻底分栏核算，避免用总手续费高估平台真实净收入；(2) 对 Top 10% 贡献账户建立费率敏感度与净留存预警，防止大户流向竞品；(3) 评估 HIP-3 构建者分成比例对协议净 Take Rate 的长期稀释影响。
- **数据限制**：17,679 笔长尾现货代币手续费缺失官方日线价格保持 `NULL`（总手续费估值覆盖率 `98.09%`）；非稳定币已估值记录采用 UTC 日终收盘价近似估值（`EOD_DAILY_CLOSE_APPROX`）。

## 6. 可复算核心 SQL（分市场分子分母对齐费率）
```sql
SELECT
        market_type,
        notional_valuation_status,
        COUNT(*) AS total_trades,
        COUNT(*) FILTER (WHERE is_fee_rate_eligible) AS aligned_trades,
        ROUND(100.0 * COUNT(*) FILTER (WHERE fee_valuation_status <> 'UNPRICED_MISSING_HISTORICAL_PX') / COUNT(*), 2) AS fee_val_cov_pct,
        ROUND(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS aligned_notional_usd,
        ROUND(SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS user_total_fee_usd,
        ROUND(SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS protocol_net_fee_usd,
        ROUND(SUM(builder_fee_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS builder_fee_usd,
        ROUND(SUM(maker_rebate_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS maker_rebate_usd,
        ROUND((SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible)
               / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0)) * 10000.0, 3) AS eff_user_fee_bps,
        ROUND((SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible)
               / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0)) * 10000.0, 3) AS eff_protocol_net_bps
    FROM main_intermediate.fact_trades
    GROUP BY 1, 2
    ORDER BY aligned_notional_usd DESC NULLS LAST
```
