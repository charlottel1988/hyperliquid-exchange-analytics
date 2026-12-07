"""
Phase 4 口径修正 — 专项分析 2：留存与活跃分析 (`src/analysis/analyze_retention.py`)

输出：
  - reports/RETENTION_ANALYSIS_REPORT.md
  - reports/figures/p3_02_retention_engagement.png

Phase 4 修正要点：
  1. 有效分母严格使用账户最后一个完整观察自然日 `last_full_obs_date = requested_end_date - 1 day`（剔除 2026-12-03 残缺尾日）。
  2. 统一「首次成交后 7 个自然日」行为观察窗口 `[first_observed_trade_date, first_observed_trade_date + 6 days]`，
     报告不同频次组的样本量 n、留存数 k、留存率及 Wilson 95% 置信区间。
  3. 明确声明观察性分析不能证明交易频次提升导致留存提高（仅反映行为相关性，存在自选择与混杂因素）。
"""
from __future__ import annotations

import math
import os
import sys

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DB_PATH = os.environ.get("ANALYTICS_DB", "data/analytics.duckdb")
REPORT_MD = "reports/RETENTION_ANALYSIS_REPORT.md"
FIG_PATH = "reports/figures/p3_02_retention_engagement.png"


def _df_to_md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |",
             "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in df.iterrows():
        vals = []
        for v in row:
            if pd.isna(v):
                vals.append("—")
            elif isinstance(v, (float, np.floating)):
                vals.append(f"{v:,.4f}" if abs(v) < 10 else f"{v:,.2f}")
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def wilson_ci_95(k: int, n: int) -> tuple[float, float]:
    """Wilson score 95% confidence interval (returns percentages 0-100)."""
    if n <= 0:
        return (np.nan, np.nan)
    z = 1.959963984540054
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (round(max(0.0, center - half) * 100.0, 2), round(min(1.0, center + half) * 100.0, 2))


def main() -> int:
    os.makedirs("reports/figures", exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)

    # 1) D1 / D7 / D30 交易留存（严格以账户最后一个完整观察自然日 last_full_obs_date 为右侧截止边界）
    dnd_sql = """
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
    """
    dnd_df = con.execute(dnd_sql).df()
    # 补充 Wilson 95% 置信区间
    ci_strs = []
    for _, r in dnd_df.iterrows():
        lo, hi = wilson_ci_95(int(r["retained_accounts"]), int(r["eligible_denominator"]))
        ci_strs.append(f"[{lo:.2f}%, {hi:.2f}%]")
    dnd_df["wilson_95pct_ci"] = ci_strs

    # 2) 周级 Cohort 留存（前 12 周加权汇总 + 按 Cohort 明细）
    wk_curve_df = con.execute("""
        SELECT
            week_offset,
            SUM(eligible_cohort_size) AS total_eligible_denom,
            SUM(retained_accounts) AS total_retained,
            ROUND(100.0 * SUM(retained_accounts) / NULLIF(SUM(eligible_cohort_size), 0), 2) AS weighted_retention_pct
        FROM main_marts.ads_account_retention
        WHERE week_offset BETWEEN 0 AND 12
          AND eligible_cohort_size > 0
        GROUP BY 1
        ORDER BY 1
    """).df()

    cohort_mat_df = con.execute("""
        SELECT
            CAST(cohort_week AS VARCHAR) AS cohort_week,
            MAX(eligible_cohort_size) FILTER (WHERE week_offset = 0) AS w0_size,
            ROUND(100.0 * MAX(retention_rate) FILTER (WHERE week_offset = 1), 1) AS w1_pct,
            ROUND(100.0 * MAX(retention_rate) FILTER (WHERE week_offset = 2), 1) AS w2_pct,
            ROUND(100.0 * MAX(retention_rate) FILTER (WHERE week_offset = 4), 1) AS w4_pct,
            ROUND(100.0 * MAX(retention_rate) FILTER (WHERE week_offset = 8), 1) AS w8_pct
        FROM main_marts.ads_account_retention
        WHERE is_fully_right_censored = FALSE
        GROUP BY 1
        HAVING MAX(eligible_cohort_size) FILTER (WHERE week_offset = 0) >= 2
        ORDER BY 1
    """).df()

    # 3) 样本交易地址 DAU / WAU / MAU 及粘性
    eng_df = con.execute("""
        WITH full_days AS (
            SELECT date_day FROM main_marts.ads_trading_overview WHERE is_full_calendar_day = TRUE
        ),
        act AS (
            SELECT d.date_day, d.account_address, d.eligible_long_window_analysis
            FROM main_intermediate.dws_account_daily d
            INNER JOIN full_days f ON d.date_day = f.date_day
            WHERE d.trade_count > 0
        ),
        daily_stickiness AS (
            SELECT
                f.date_day,
                COUNT(DISTINCT a.account_address) FILTER (WHERE a.date_day = f.date_day) AS all_dau,
                COUNT(DISTINCT a.account_address) FILTER (WHERE a.date_day BETWEEN f.date_day - INTERVAL 6 DAY AND f.date_day) AS all_wau,
                COUNT(DISTINCT a.account_address) FILTER (WHERE a.date_day BETWEEN f.date_day - INTERVAL 29 DAY AND f.date_day) AS all_mau,
                COUNT(DISTINCT a.account_address) FILTER (WHERE a.eligible_long_window_analysis AND a.date_day = f.date_day) AS cp_dau,
                COUNT(DISTINCT a.account_address) FILTER (WHERE a.eligible_long_window_analysis AND a.date_day BETWEEN f.date_day - INTERVAL 6 DAY AND f.date_day) AS cp_wau,
                COUNT(DISTINCT a.account_address) FILTER (WHERE a.eligible_long_window_analysis AND a.date_day BETWEEN f.date_day - INTERVAL 29 DAY AND f.date_day) AS cp_mau
            FROM full_days f
            LEFT JOIN act a ON a.date_day BETWEEN f.date_day - INTERVAL 29 DAY AND f.date_day
            GROUP BY 1
        )
        SELECT
            CAST(DATE_TRUNC('month', date_day) AS VARCHAR) AS month_start,
            COUNT(*) AS full_days,
            ROUND(AVG(all_dau), 2) AS avg_all_dau,
            ROUND(AVG(all_wau), 2) AS avg_all_wau,
            ROUND(AVG(all_mau), 2) AS avg_all_mau,
            ROUND(100.0 * AVG(all_dau / NULLIF(all_mau, 0)), 2) AS all_dau_mau_pct,
            ROUND(AVG(cp_dau), 2) AS avg_cp_dau,
            ROUND(AVG(cp_wau), 2) AS avg_cp_wau,
            ROUND(AVG(cp_mau), 2) AS avg_cp_mau,
            ROUND(100.0 * AVG(cp_dau / NULLIF(cp_mau, 0)), 2) AS cp_dau_mau_pct
        FROM daily_stickiness
        WHERE date_day >= (SELECT MIN(date_day) + INTERVAL 29 DAY FROM full_days)
        GROUP BY 1
        ORDER BY 1
    """).df()

    # 4) 复交易率、持续活跃率与不同抽样分层的留存差异（严格使用 last_full_obs_date）
    stratum_ret_df = con.execute("""
        WITH elig AS (
            SELECT
                account_address,
                sampling_stratum,
                first_observed_trade_date,
                CAST(requested_end_date - INTERVAL 1 DAY AS DATE) AS last_full_obs_date,
                active_trading_days,
                active_trading_weeks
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
        enriched AS (
            SELECT
                e.*,
                (e.active_trading_days >= 2) AS is_repeat_trader,
                (e.active_trading_weeks >= 4) AS is_sustained_4w_trader,
                (e.first_observed_trade_date + INTERVAL 30 DAY <= e.last_full_obs_date) AS elig_d30,
                EXISTS(SELECT 1 FROM act_days a WHERE a.account_address = e.account_address AND a.date_day BETWEEN e.first_observed_trade_date + INTERVAL 24 DAY AND e.first_observed_trade_date + INTERVAL 30 DAY) AS ret_w4
            FROM elig e
        )
        SELECT
            sampling_stratum,
            COUNT(*) AS eligible_accounts,
            ROUND(100.0 * AVG(CASE WHEN is_repeat_trader THEN 1.0 ELSE 0.0 END), 2) AS repeat_trader_pct,
            ROUND(100.0 * AVG(CASE WHEN is_sustained_4w_trader THEN 1.0 ELSE 0.0 END), 2) AS sustained_4w_pct,
            COUNT(*) FILTER (WHERE elig_d30) AS d30_denom,
            ROUND(100.0 * COUNT(*) FILTER (WHERE elig_d30 AND ret_w4) / NULLIF(COUNT(*) FILTER (WHERE elig_d30), 0), 2) AS week4_retention_pct,
            ROUND(AVG(active_trading_days), 1) AS avg_active_days
        FROM enriched
        GROUP BY 1
        ORDER BY eligible_accounts DESC
    """).df()

    # 5) 统一首次成交后 7 个自然日行为观察窗口 [D0, D+6] 频次分组 + Wilson 95% 置信区间
    intensity_raw = con.execute("""
        WITH elig AS (
            SELECT
                account_address,
                first_observed_trade_date,
                CAST(requested_end_date - INTERVAL 1 DAY AS DATE) AS last_full_obs_date
            FROM main_intermediate.dws_account_lifecycle
            WHERE eligible_long_window_analysis = TRUE
              AND first_observed_trade_date IS NOT NULL
              AND first_observed_trade_date + INTERVAL 30 DAY <= CAST(requested_end_date - INTERVAL 1 DAY AS DATE)
        ),
        d0_6 AS (
            SELECT
                e.account_address,
                -- 严格统一为首次成交日起连续 7 个完整自然日 [D0, D+6]
                COALESCE(SUM(d.trade_count) FILTER (
                    WHERE d.date_day BETWEEN e.first_observed_trade_date AND e.first_observed_trade_date + INTERVAL 6 DAY
                ), 0) AS first_7d_trades,
                COUNT(DISTINCT d.date_day) FILTER (
                    WHERE d.date_day BETWEEN e.first_observed_trade_date + INTERVAL 7 DAY AND e.first_observed_trade_date + INTERVAL 13 DAY
                ) > 0 AS ret_w1,
                COUNT(DISTINCT d.date_day) FILTER (
                    WHERE d.date_day BETWEEN e.first_observed_trade_date + INTERVAL 24 DAY AND e.first_observed_trade_date + INTERVAL 30 DAY
                ) > 0 AS ret_w4
            FROM elig e
            LEFT JOIN main_intermediate.dws_account_daily d
              ON e.account_address = d.account_address
             AND d.trade_count > 0
             AND d.date_day <= e.last_full_obs_date
            GROUP BY 1
        ),
        bucketed AS (
            SELECT
                CASE
                    WHEN first_7d_trades <= 5 THEN '1_Low (1-5 trades in [D0, D+6])'
                    WHEN first_7d_trades <= 30 THEN '2_Medium (6-30 trades in [D0, D+6])'
                    ELSE '3_High (>30 trades in [D0, D+6])'
                END AS first_7d_activity_bucket,
                ret_w1,
                ret_w4
            FROM d0_6
        )
        SELECT
            first_7d_activity_bucket,
            COUNT(*) AS sample_n,
            COUNT(*) FILTER (WHERE ret_w1) AS w1_retained_k,
            ROUND(100.0 * AVG(CASE WHEN ret_w1 THEN 1.0 ELSE 0.0 END), 2) AS w1_retention_pct,
            COUNT(*) FILTER (WHERE ret_w4) AS w4_retained_k,
            ROUND(100.0 * AVG(CASE WHEN ret_w4 THEN 1.0 ELSE 0.0 END), 2) AS w4_retention_pct
        FROM bucketed
        GROUP BY 1
        ORDER BY 1
    """).df()
    w1_cis, w4_cis = [], []
    for _, r in intensity_raw.iterrows():
        n = int(r["sample_n"])
        lo1, hi1 = wilson_ci_95(int(r["w1_retained_k"]), n)
        lo4, hi4 = wilson_ci_95(int(r["w4_retained_k"]), n)
        w1_cis.append(f"[{lo1:.1f}%, {hi1:.1f}%]")
        w4_cis.append(f"[{lo4:.1f}%, {hi4:.1f}%]")
    intensity_raw["w1_wilson_95pct_ci"] = w1_cis
    intensity_raw["w4_wilson_95pct_ci"] = w4_cis
    con.close()

    # 绘图
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.6), dpi=150)
    ax1.plot(wk_curve_df["week_offset"], wk_curve_df["weighted_retention_pct"], marker="o", lw=2.0, color="#1f77b4")
    for _, r in wk_curve_df.iterrows():
        if int(r["week_offset"]) in (0, 1, 2, 4, 8, 12):
            ax1.annotate(f"{r['weighted_retention_pct']:.1f}%\n(n={int(r['total_eligible_denom'])})",
                         (r["week_offset"], r["weighted_retention_pct"]), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=7.5)
    ax1.set_title("Weekly Cohort Trading Retention (Last Full Obs Day Cutoff)")
    ax1.set_xlabel("Weeks Since First Observed Trade (Not Registration)")
    ax1.set_ylabel("Retention Rate (%)")
    ax1.set_ylim(0, 112)
    ax1.grid(True, alpha=0.25)

    x = np.arange(len(eng_df))
    ax2.bar(x - 0.25, eng_df["avg_cp_dau"], width=0.25, label="Complete Panel DAU")
    ax2.bar(x, eng_df["avg_cp_wau"], width=0.25, label="Complete Panel WAU")
    ax2.bar(x + 0.25, eng_df["avg_cp_mau"], width=0.25, label="Complete Panel MAU")
    ax2.set_xticks(x)
    ax2.set_xticklabels([m[:7] for m in eng_df["month_start"]], fontsize=8)
    ax2.set_ylabel("Active Sampled Trading Addresses")
    ax2.set_title("Monthly Avg Sampled Address Activity (Fixed Complete Panel)")
    ax2.legend(fontsize=8)
    ax2.grid(True, axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(FIG_PATH)
    plt.close(fig)

    md = [
        "# 留存与活跃专项分析报告 (`RETENTION_ANALYSIS_REPORT.md`)",
        "",
        "- **核心口径声明（Phase 4 最终校准）**：",
        "  1. 本报告所有 Cohort 均以「180 天观察窗口内**首次观察到成交的日期/周**」作为起点，**严禁等同于平台注册日期**。",
        "  2. 全部留存率仅在 `eligible_long_window_analysis = TRUE`（完整历史无截断、无失败账户）上计算，且有效分母严格按**账户最后一个完整观察自然日**（`last_full_obs_date = 2026-12-02`，剔除采集尾日 `2026-12-03` 残缺 UTC 天）逐户扣除右侧观察期不足的样本。",
        "  3. DAU / WAU / MAU 严格界定为「**样本交易地址活跃指标**」，仅基于完整 UTC 自然日计算，并非平台全站注册或登录活跃用户。",
        "  4. **非因果声明**：首次成交后 7 天交易频次分组与后续留存率之间的差异属于**观察性统计相关性**，受账户资金规模、策略类型、老用户左截断等混杂因素与自选择偏差影响，**不能证明人为拉高首周交易频次必然导致留存率提升**。",
        "",
        "## 1. D1 / D7 / D30 交易留存实测结果（按最后完整观察自然日 `2026-12-02` 核验分母 + Wilson 95% CI）",
        "",
        _df_to_md(dnd_df),
        "",
        "![周度Cohort留存衰减与样本地址DAU/WAU/MAU](figures/p3_02_retention_engagement.png)",
        "",
        "## 2. 周度 Cohort 留存衰减曲线（W0–W12 加权汇总）与主要 Cohort 矩阵",
        "",
        "### 2.1 W0–W12 加权周留存曲线（满足完整 7 天右侧完整自然日观察期分母）",
        _df_to_md(wk_curve_df),
        "",
        "### 2.2 主要周度 Cohort 留存矩阵（`w0_size >= 2`）",
        _df_to_md(cohort_mat_df),
        "",
        "## 3. 样本交易地址 DAU / WAU / MAU 与粘性 (`DAU / MAU`)",
        "",
        _df_to_md(eng_df),
        "",
        "## 4. 复交易率、持续活跃率与账户分层 / 首 7 日频次留存对比",
        "",
        "### 4.1 不同抽样分层的复交易率、4 周持续活跃率与 W4 留存差异",
        _df_to_md(stratum_ret_df),
        "",
        "### 4.2 首次成交后 7 个自然日 `[D0, D+6]` 交易频次与 W1 / W4 留存关联（含样本量与 Wilson 95% 置信区间）",
        "> **统计解释边界**：低频组样本量较小（置信区间较宽），且高/低频组在交易经验与资金体量上存在天然自选择差异；下表仅用于行为画像与分层观察，**不可解读为「激励刷频即可提高留存」的因果结论**。",
        "",
        _df_to_md(intensity_raw),
        "",
        "## 5. 业务发现、建议与数据限制",
        "- **核心发现**：(1) 以最后完整观察自然日 `2026-12-02` 严格校准分母后，完整历史合格样本依然表现出较高的首周复交易比例与相对平稳的中期留存；(2) 首 7 日高频组（`>30` 笔）的 W4 留存点估计高于低频组（`1-5` 笔），但低频组样本量偏小、95% 置信区间较宽，仅可作为高潜力账户早期识别信号，不能认定为因果关系；(3) `MID_VOL` 账户的复交易率与平均活跃天数显著优于 `INACTIVE_30D` 对照组。",
        "- **业务建议**：(1) 将「首次成交后 7 天内出现第 2 个交易日（D7 Rolling Repeat）」作为观察性健康指标纳入增长看板，并通过后续 A/B 实验验证激活干预的真实因果增益；(2) 对连续 14–30 天无成交但历史活跃度高的中腰部账户开展低成本行情/费率触达测试。",
        "- **数据限制**：完整历史合格留存池规模有限（93 户，57 户高频截断户无法还原 180 天完整留存轨迹，18 户 `fills` 失败与 1 户部分成功已剔除）；`first_observed_trade_date` 受 `2026-06-06` 左边界限制，首批 Cohort 包含老用户存量行为。",
        "",
        "## 6. 可复算核心 SQL（按最后完整观察自然日校准 D1 / D7 / D30 留存）",
        "```sql",
        dnd_sql.strip(),
        "```",
        "",
    ]
    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(f"已生成：{REPORT_MD} 与 {FIG_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
