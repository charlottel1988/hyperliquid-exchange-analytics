# 留存与活跃专项分析报告 (`RETENTION_ANALYSIS_REPORT.md`)

- **核心口径声明（Phase 4 最终校准）**：
  1. 本报告所有 Cohort 均以「180 天观察窗口内**首次观察到成交的日期/周**」作为起点，**严禁等同于平台注册日期**。
  2. 全部留存率仅在 `eligible_long_window_analysis = TRUE`（完整历史无截断、无失败账户）上计算，且有效分母严格按**账户最后一个完整观察自然日**（`last_full_obs_date = 2026-12-02`，剔除采集尾日 `2026-12-03` 残缺 UTC 天）逐户扣除右侧观察期不足的样本。
  3. DAU / WAU / MAU 严格界定为「**样本交易地址活跃指标**」，仅基于完整 UTC 自然日计算，并非平台全站注册或登录活跃用户。
  4. **非因果声明**：首次成交后 7 天交易频次分组与后续留存率之间的差异属于**观察性统计相关性**，受账户资金规模、策略类型、老用户左截断等混杂因素与自选择偏差影响，**不能证明人为拉高首周交易频次必然导致留存率提升**。

## 1. D1 / D7 / D30 交易留存实测结果（按最后完整观察自然日 `2026-12-02` 核验分母 + Wilson 95% CI）

| metric | eligible_denominator | retained_accounts | retention_pct | wilson_95pct_ci |
| --- | --- | --- | --- | --- |
| D1_Exact (Day +1) | 92 | 52 | 56.52 | [46.33%, 66.19%] |
| D7_Exact (Day +7) | 90 | 40 | 44.44 | [34.62%, 54.73%] |
| D7_Rolling (Days +1..+7 Repeat) | 90 | 77 | 85.56 | [76.84%, 91.36%] |
| D30_Exact (Day +30) | 82 | 30 | 36.59 | [26.98%, 47.39%] |
| D30_Week4 (Days +24..+30) | 82 | 55 | 67.07 | [56.34%, 76.28%] |

![周度Cohort留存衰减与样本地址DAU/WAU/MAU](figures/p3_02_retention_engagement.png)

## 2. 周度 Cohort 留存衰减曲线（W0–W12 加权汇总）与主要 Cohort 矩阵

### 2.1 W0–W12 加权周留存曲线（满足完整 7 天右侧完整自然日观察期分母）
| week_offset | total_eligible_denom | total_retained | weighted_retention_pct |
| --- | --- | --- | --- |
| 0.0000 | 91.00 | 91.00 | 100.00 |
| 1.0000 | 88.00 | 69.00 | 78.41 |
| 2.0000 | 84.00 | 58.00 | 69.05 |
| 3.0000 | 83.00 | 57.00 | 68.67 |
| 4.0000 | 82.00 | 55.00 | 67.07 |
| 5.0000 | 81.00 | 56.00 | 69.14 |
| 6.0000 | 80.00 | 49.00 | 61.25 |
| 7.0000 | 79.00 | 44.00 | 55.70 |
| 8.0000 | 79.00 | 40.00 | 50.63 |
| 9.0000 | 78.00 | 43.00 | 55.13 |
| 10.00 | 77.00 | 37.00 | 48.05 |
| 11.00 | 77.00 | 43.00 | 55.84 |
| 12.00 | 76.00 | 42.00 | 55.26 |

### 2.2 主要周度 Cohort 留存矩阵（`w0_size >= 2`）
| cohort_week | w0_size | w1_pct | w2_pct | w4_pct | w8_pct |
| --- | --- | --- | --- | --- | --- |
| 2026-06-01 | 34 | 100.00 | 91.20 | 82.40 | 70.60 |
| 2026-06-08 | 11 | 81.80 | 72.70 | 72.70 | 54.50 |
| 2026-06-15 | 7 | 57.10 | 71.40 | 42.90 | 14.30 |
| 2026-06-22 | 6 | 50.00 | 33.30 | 33.30 | 33.30 |
| 2026-06-29 | 3 | 33.30 | 33.30 | 33.30 | 33.30 |
| 2026-07-06 | 2 | 100.00 | 0.0000 | 0.0000 | 0.0000 |
| 2026-08-03 | 2 | 100.00 | 50.00 | 50.00 | 0.0000 |
| 2026-08-10 | 2 | 50.00 | 50.00 | 50.00 | 100.00 |
| 2026-08-17 | 2 | 0.0000 | 0.0000 | 50.00 | 50.00 |
| 2026-08-24 | 5 | 100.00 | 40.00 | 60.00 | 20.00 |
| 2026-11-16 | 4 | 25.00 | — | — | — |
| 2026-11-23 | 3 | — | — | — | — |

## 3. 样本交易地址 DAU / WAU / MAU 与粘性 (`DAU / MAU`)

| month_start | full_days | avg_all_dau | avg_all_wau | avg_all_mau | all_dau_mau_pct | avg_cp_dau | avg_cp_wau | avg_cp_mau | cp_dau_mau_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-07-01 | 26 | 33.19 | 56.65 | 76.62 | 43.27 | 23.27 | 42.38 | 60.04 | 38.70 |
| 2026-08-01 | 31 | 32.35 | 56.81 | 78.03 | 41.50 | 20.58 | 38.84 | 57.26 | 36.05 |
| 2026-09-01 | 30 | 37.73 | 60.97 | 86.77 | 43.46 | 22.43 | 39.30 | 59.97 | 37.43 |
| 2026-10-01 | 31 | 35.81 | 59.23 | 83.77 | 42.75 | 22.16 | 40.13 | 58.26 | 37.96 |
| 2026-11-01 | 30 | 41.17 | 74.50 | 99.10 | 42.19 | 27.73 | 54.33 | 70.67 | 39.72 |
| 2026-12-01 | 2 | 36.50 | 70.00 | 120.50 | 30.31 | 26.00 | 52.00 | 84.00 | 30.96 |

## 4. 复交易率、持续活跃率与账户分层 / 首 7 日频次留存对比

### 4.1 不同抽样分层的复交易率、4 周持续活跃率与 W4 留存差异
| sampling_stratum | eligible_accounts | repeat_trader_pct | sustained_4w_pct | d30_denom | week4_retention_pct | avg_active_days |
| --- | --- | --- | --- | --- | --- | --- |
| LOW_VOL | 53 | 94.34 | 81.13 | 46 | 69.57 | 44.20 |
| MID_VOL | 22 | 100.00 | 95.45 | 21 | 71.43 | 69.00 |
| INACTIVE_30D | 7 | 85.71 | 85.71 | 7 | 57.14 | 19.40 |
| HIGH_VOL | 6 | 100.00 | 100.00 | 6 | 33.33 | 31.00 |
| RECENT_TRADES | 5 | 100.00 | 40.00 | 2 | 100.00 | 27.20 |

### 4.2 首次成交后 7 个自然日 `[D0, D+6]` 交易频次与 W1 / W4 留存关联（含样本量与 Wilson 95% 置信区间）
> **统计解释边界**：低频组样本量较小（置信区间较宽），且高/低频组在交易经验与资金体量上存在天然自选择差异；下表仅用于行为画像与分层观察，**不可解读为「激励刷频即可提高留存」的因果结论**。

| first_7d_activity_bucket | sample_n | w1_retained_k | w1_retention_pct | w4_retained_k | w4_retention_pct | w1_wilson_95pct_ci | w4_wilson_95pct_ci |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1_Low (1-5 trades in [D0, D+6]) | 7 | 3 | 42.86 | 2 | 28.57 | [15.8%, 75.0%] | [8.2%, 64.1%] |
| 2_Medium (6-30 trades in [D0, D+6]) | 17 | 11 | 64.71 | 11 | 64.71 | [41.3%, 82.7%] | [41.3%, 82.7%] |
| 3_High (>30 trades in [D0, D+6]) | 58 | 48 | 82.76 | 42 | 72.41 | [71.1%, 90.4%] | [59.8%, 82.2%] |

## 5. 业务发现、建议与数据限制
- **核心发现**：(1) 以最后完整观察自然日 `2026-12-02` 严格校准分母后，完整历史合格样本依然表现出较高的首周复交易比例与相对平稳的中期留存；(2) 首 7 日高频组（`>30` 笔）的 W4 留存点估计高于低频组（`1-5` 笔），但低频组样本量偏小、95% 置信区间较宽，仅可作为高潜力账户早期识别信号，不能认定为因果关系；(3) `MID_VOL` 账户的复交易率与平均活跃天数显著优于 `INACTIVE_30D` 对照组。
- **业务建议**：(1) 将「首次成交后 7 天内出现第 2 个交易日（D7 Rolling Repeat）」作为观察性健康指标纳入增长看板，并通过后续 A/B 实验验证激活干预的真实因果增益；(2) 对连续 14–30 天无成交但历史活跃度高的中腰部账户开展低成本行情/费率触达测试。
- **数据限制**：完整历史合格留存池规模有限（93 户，57 户高频截断户无法还原 180 天完整留存轨迹，18 户 `fills` 失败与 1 户部分成功已剔除）；`first_observed_trade_date` 受 `2026-06-06` 左边界限制，首批 Cohort 包含老用户存量行为。

## 6. 可复算核心 SQL（按最后完整观察自然日校准 D1 / D7 / D30 留存）
```sql
WITH elig AS (
        SELECT
            account_address,
            sampling_stratum,
            first_observed_trade_date,
            CAST(requested_end_date - INTERVAL 1 DAY AS DATE) AS last_full_obs_date
        FROM main_intermediate.dws_account_lifecycle
        WHERE eligible_long_window_analysis = TRUE
          AND first_observed_trade_date IS NOT NULL
          AND first_observed_trade_date <= CAST(requested_end_date - INTERVAL 1 DAY AS DATE)
    ),
    act_days AS (
        SELECT DISTINCT d.account_address, d.date_day
        FROM main_intermediate.dws_account_daily d
        INNER JOIN main_marts.ads_trading_overview o ON d.date_day = o.date_day
        WHERE d.trade_count > 0 AND o.is_full_calendar_day = TRUE
    ),
    flags AS (
        SELECT
            e.account_address,
            e.sampling_stratum,
            -- 有效分母：账户最后一个完整观察自然日必须覆盖 +1 / +7 / +30 天
            (e.first_observed_trade_date + INTERVAL 1 DAY <= e.last_full_obs_date) AS elig_d1,
            (e.first_observed_trade_date + INTERVAL 7 DAY <= e.last_full_obs_date) AS elig_d7,
            (e.first_observed_trade_date + INTERVAL 30 DAY <= e.last_full_obs_date) AS elig_d30,
            EXISTS(SELECT 1 FROM act_days a WHERE a.account_address = e.account_address AND a.date_day = e.first_observed_trade_date + INTERVAL 1 DAY) AS ret_d1_exact,
            EXISTS(SELECT 1 FROM act_days a WHERE a.account_address = e.account_address AND a.date_day = e.first_observed_trade_date + INTERVAL 7 DAY) AS ret_d7_exact,
            EXISTS(SELECT 1 FROM act_days a WHERE a.account_address = e.account_address AND a.date_day BETWEEN e.first_observed_trade_date + INTERVAL 1 DAY AND e.first_observed_trade_date + INTERVAL 7 DAY) AS ret_d7_window,
            EXISTS(SELECT 1 FROM act_days a WHERE a.account_address = e.account_address AND a.date_day = e.first_observed_trade_date + INTERVAL 30 DAY) AS ret_d30_exact,
            EXISTS(SELECT 1 FROM act_days a WHERE a.account_address = e.account_address AND a.date_day BETWEEN e.first_observed_trade_date + INTERVAL 24 DAY AND e.first_observed_trade_date + INTERVAL 30 DAY) AS ret_d30_week4
        FROM elig e
    )
    SELECT
        'D1_Exact (Day +1)' AS metric,
        COUNT(*) FILTER (WHERE elig_d1) AS eligible_denominator,
        COUNT(*) FILTER (WHERE elig_d1 AND ret_d1_exact) AS retained_accounts,
        ROUND(100.0 * COUNT(*) FILTER (WHERE elig_d1 AND ret_d1_exact) / NULLIF(COUNT(*) FILTER (WHERE elig_d1), 0), 2) AS retention_pct
    FROM flags
    UNION ALL
    SELECT 'D7_Exact (Day +7)', COUNT(*) FILTER (WHERE elig_d7), COUNT(*) FILTER (WHERE elig_d7 AND ret_d7_exact),
           ROUND(100.0 * COUNT(*) FILTER (WHERE elig_d7 AND ret_d7_exact) / NULLIF(COUNT(*) FILTER (WHERE elig_d7), 0), 2)
    FROM flags
    UNION ALL
    SELECT 'D7_Rolling (Days +1..+7 Repeat)', COUNT(*) FILTER (WHERE elig_d7), COUNT(*) FILTER (WHERE elig_d7 AND ret_d7_window),
           ROUND(100.0 * COUNT(*) FILTER (WHERE elig_d7 AND ret_d7_window) / NULLIF(COUNT(*) FILTER (WHERE elig_d7), 0), 2)
    FROM flags
    UNION ALL
    SELECT 'D30_Exact (Day +30)', COUNT(*) FILTER (WHERE elig_d30), COUNT(*) FILTER (WHERE elig_d30 AND ret_d30_exact),
           ROUND(100.0 * COUNT(*) FILTER (WHERE elig_d30 AND ret_d30_exact) / NULLIF(COUNT(*) FILTER (WHERE elig_d30), 0), 2)
    FROM flags
    UNION ALL
    SELECT 'D30_Week4 (Days +24..+30)', COUNT(*) FILTER (WHERE elig_d30), COUNT(*) FILTER (WHERE elig_d30 AND ret_d30_week4),
           ROUND(100.0 * COUNT(*) FILTER (WHERE elig_d30 AND ret_d30_week4) / NULLIF(COUNT(*) FILTER (WHERE elig_d30), 0), 2)
    FROM flags
```
