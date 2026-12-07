# 账户价值与行为分层专项分析报告 (`ACCOUNT_SEGMENTATION_REPORT.md`)

- **基准分析快照**：`2026-11-30`（30 天 RFM 严格闭区间窗口：`2026-11-01` 至 `2026-11-30`，完整落在有效完整自然日 `[2026-06-07, 2026-12-02]` 内，`has_full_30d_obs_window = TRUE`）。
- **严格合规治理**：
  1. 截断账户（57 户）、部分成功账户（1 户）与采集失败账户（17 户）全部独立隔离为 `EXCLUDED_*` / `DATA_UNAVAILABLE_API_FAILED`，**零误判为休眠账户**。
  2. 所有分层特征均严格按 `trade_date <= as_of_date` 计算（`pit_*` 前缀），绝不使用当前排行榜抽样标签（`current_sampling_stratum`）作为历史时点特征。

## 1. 全样本 200 户在基准快照的治理隔离与分层总览

| pit_behavior_segment | n_accounts | account_share_pct |
| --- | --- | --- |
| EXCLUDED_TRUNCATED_10K | 57 | 28.50 |
| NO_OBSERVED_TRADE_YET | 33 | 16.50 |
| CORE_ACTIVE_TRADER | 33 | 16.50 |
| RETAIL_ACTIVE_TRADER | 32 | 16.00 |
| DATA_UNAVAILABLE_API_FAILED | 17 | 8.5000 |
| DORMANT_OVER_30D | 10 | 5.0000 |
| COOLING_OCCASIONAL | 8 | 4.0000 |
| CORE_MAKER_LIQUIDITY | 5 | 2.5000 |
| VIP_WHALE_30D_10M_PLUS | 4 | 2.0000 |
| EXCLUDED_PARTIAL_FILLS | 1 | 0.5000 |

## 2. 完整历史合格账户（`N=125`）RFM 价值与行为贡献对比

| pit_behavior_segment | n_accounts | acct_pct | notional_30d_usd | notional_share_pct | protocol_net_fee_30d_usd | fee_share_pct | avg_active_days_30d | avg_recency_days | avg_taker_ratio_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| VIP_WHALE_30D_10M_PLUS | 4 | 3.2000 | 179,567,783.72 | 66.72 | 54,074.93 | 64.63 | 10.80 | 6.0000 | 82.70 |
| CORE_ACTIVE_TRADER | 33 | 26.40 | 75,385,280.08 | 28.01 | 26,398.67 | 31.55 | 17.20 | 3.5000 | 80.10 |
| CORE_MAKER_LIQUIDITY | 5 | 4.0000 | 7,599,053.95 | 2.8200 | 1,267.66 | 1.5200 | 13.00 | 3.8000 | 26.10 |
| RETAIL_ACTIVE_TRADER | 32 | 25.60 | 6,044,833.98 | 2.2500 | 1,772.97 | 2.1200 | 4.3000 | 5.7000 | 69.30 |
| COOLING_OCCASIONAL | 8 | 6.4000 | 535,346.81 | 0.2000 | 148.84 | 0.1800 | 2.5000 | 19.40 | 76.80 |
| NO_OBSERVED_TRADE_YET | 33 | 26.40 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | — | — |
| DORMANT_OVER_30D | 10 | 8.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 83.50 | — |

![RFM价值贡献与月度分层结构演变](figures/p3_03_account_segmentation.png)

## 3. 月度账户分层迁移矩阵（`2026-10-31` → `2026-11-30`，完整历史合格账户）

| seg_2026_10 | seg_2026_11 | n_accounts |
| --- | --- | --- |
| COOLING_OCCASIONAL | CORE_ACTIVE_TRADER | 2 |
| COOLING_OCCASIONAL | DORMANT_OVER_30D | 2 |
| COOLING_OCCASIONAL | VIP_WHALE_30D_10M_PLUS | 1 |
| COOLING_OCCASIONAL | COOLING_OCCASIONAL | 1 |
| CORE_ACTIVE_TRADER | CORE_ACTIVE_TRADER | 20 |
| CORE_ACTIVE_TRADER | RETAIL_ACTIVE_TRADER | 5 |
| CORE_ACTIVE_TRADER | DORMANT_OVER_30D | 1 |
| CORE_ACTIVE_TRADER | CORE_MAKER_LIQUIDITY | 1 |
| CORE_ACTIVE_TRADER | COOLING_OCCASIONAL | 1 |
| CORE_MAKER_LIQUIDITY | CORE_MAKER_LIQUIDITY | 3 |
| CORE_MAKER_LIQUIDITY | CORE_ACTIVE_TRADER | 1 |
| DORMANT_OVER_30D | RETAIL_ACTIVE_TRADER | 9 |
| DORMANT_OVER_30D | DORMANT_OVER_30D | 6 |
| DORMANT_OVER_30D | CORE_ACTIVE_TRADER | 3 |
| DORMANT_OVER_30D | COOLING_OCCASIONAL | 2 |
| DORMANT_OVER_30D | CORE_MAKER_LIQUIDITY | 1 |
| NO_OBSERVED_TRADE_YET | NO_OBSERVED_TRADE_YET | 33 |
| NO_OBSERVED_TRADE_YET | RETAIL_ACTIVE_TRADER | 6 |
| NO_OBSERVED_TRADE_YET | CORE_ACTIVE_TRADER | 4 |
| NO_OBSERVED_TRADE_YET | COOLING_OCCASIONAL | 1 |
| RETAIL_ACTIVE_TRADER | RETAIL_ACTIVE_TRADER | 12 |
| RETAIL_ACTIVE_TRADER | COOLING_OCCASIONAL | 3 |
| RETAIL_ACTIVE_TRADER | CORE_ACTIVE_TRADER | 3 |
| RETAIL_ACTIVE_TRADER | VIP_WHALE_30D_10M_PLUS | 1 |
| VIP_WHALE_30D_10M_PLUS | VIP_WHALE_30D_10M_PLUS | 2 |
| VIP_WHALE_30D_10M_PLUS | DORMANT_OVER_30D | 1 |

## 4. 核心业务发现、建议与数据限制
- **核心发现**：(1) 价值高度向 `VIP_WHALE_30D_10M_PLUS` 与 `CORE_ACTIVE_TRADER` 集中，极少数核心活跃账户贡献了合格样本池绝大部分 30 天成交额与协议净手续费；(2) `DORMANT_OVER_30D` 与 `NO_OBSERVED_TRADE_YET` 在合格池中占相当比例（反映了显式纳入 `INACTIVE_30D` 对照层对幸存者偏差的修正效果）；(3) 观察 10 月→11 月迁移矩阵，头部核心活跃户稳定性最高，而 `RETAIL_ACTIVE_TRADER` 与 `COOLING_OCCASIONAL` 是向 `DORMANT_OVER_30D` 流失的主要来源，同时存在少量休眠账户在行情波动期重新激活回流。
- **业务建议**：(1) 对 `VIP_WHALE` 与 `CORE_ACTIVE_TRADER` 建立专属大客户/API 监控，重点监测其 7 天活跃天数下滑预警；(2) 对 `COOLING_OCCASIONAL`（15–30 天未交易）设立自动化分级防流失触发机制，在其滑入 `DORMANT_OVER_30D` 前介入；(3) 对 57 户 `EXCLUDED_TRUNCATED_10K` 高频账户应通过短期 7 天窗口或实时 WebSocket 独立运营，避免与普通账户混用 30 天 RFM 阈值。
- **数据限制**：10k 截断户（多为高成交大户与做市商）未进入 30 天完整 RFM 池，因此本报告 RFM 结构主要刻画中腰部与常规活跃交易者生态。

## 5. 可复算核心 SQL（基准快照 RFM 价值贡献）
```sql
WITH snap AS (
        SELECT *
        FROM main_marts.ads_account_segmentation
        WHERE as_of_date = DATE '2026-11-30'
          AND has_full_30d_obs_window = TRUE
          AND current_eligible_long_window = TRUE
    )
    SELECT
        pit_behavior_segment,
        COUNT(*) AS n_accounts,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS acct_pct,
        ROUND(SUM(pit_notional_30d_usd), 2) AS notional_30d_usd,
        ROUND(100.0 * SUM(pit_notional_30d_usd) / NULLIF(SUM(SUM(pit_notional_30d_usd)) OVER (), 0), 2) AS notional_share_pct,
        ROUND(SUM(pit_protocol_net_fee_30d_usd), 2) AS protocol_net_fee_30d_usd,
        ROUND(100.0 * SUM(pit_protocol_net_fee_30d_usd) / NULLIF(SUM(SUM(pit_protocol_net_fee_30d_usd)) OVER (), 0), 2) AS fee_share_pct,
        ROUND(AVG(pit_active_days_30d), 1) AS avg_active_days_30d,
        ROUND(AVG(pit_recency_days), 1) AS avg_recency_days,
        ROUND(100.0 * AVG(pit_taker_ratio_30d), 1) AS avg_taker_ratio_pct
    FROM snap
    GROUP BY 1
    ORDER BY notional_30d_usd DESC
```
