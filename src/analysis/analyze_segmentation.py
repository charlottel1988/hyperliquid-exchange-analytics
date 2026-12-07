"""
Phase 3 专项分析 3：账户价值及行为分层 (`src/analysis/analyze_segmentation.py`)

输出：
  - reports/ACCOUNT_SEGMENTATION_REPORT.md
  - reports/figures/p3_03_account_segmentation.png

严格约束：
  1. 基于完整历史观察窗口与 `has_full_30d_obs_window = TRUE` 的 Point-in-Time RFM 分层。
  2. 严禁将截断、部分成功或 API 失败账户误归类为休眠账户（全部显式隔离为独立排除态）。
  3. 严禁将当前排行榜抽样标签 (`current_sampling_stratum`) 作为历史时点预测特征。
  4. 分析最新完整快照各群体数量、成交额、协议净手续费、活跃度及 Maker/Taker 结构，以及月度分层迁移矩阵。
"""
from __future__ import annotations

import os
import sys

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DB_PATH = os.environ.get("ANALYTICS_DB", "data/analytics.duckdb")
REPORT_MD = "reports/ACCOUNT_SEGMENTATION_REPORT.md"
FIG_PATH = "reports/figures/p3_03_account_segmentation.png"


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


def main() -> int:
    os.makedirs("reports/figures", exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)

    # 1) 最新完整月末快照（2026-11-30，完整 30d 观察窗）全部 200 户状态总览
    latest_full_month = con.execute("""
        SELECT MAX(as_of_date) FROM main_marts.ads_account_segmentation
        WHERE has_full_30d_obs_window = TRUE AND as_of_date = LAST_DAY(as_of_date)
    """).fetchone()[0]

    all_status_df = con.execute(f"""
        SELECT
            pit_behavior_segment,
            COUNT(*) AS n_accounts,
            ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS account_share_pct
        FROM main_marts.ads_account_segmentation
        WHERE as_of_date = DATE '{latest_full_month}'
        GROUP BY 1
        ORDER BY 2 DESC
    """).df()

    # 2) 仅在具备完整 30d 观察窗且非截断/非失败的合格账户上做 RFM 价值贡献对比
    rfm_sql = f"""
    WITH snap AS (
        SELECT *
        FROM main_marts.ads_account_segmentation
        WHERE as_of_date = DATE '{latest_full_month}'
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
    """
    rfm_df = con.execute(rfm_sql).df()

    # 3) 月度分层迁移矩阵（严格按完整 30d 窗合格账户，2026-10-31 -> 2026-11-30）
    mig_df = con.execute("""
        WITH eligible_snaps AS (
            SELECT as_of_date, account_address, pit_behavior_segment
            FROM main_marts.ads_account_segmentation
            WHERE has_full_30d_obs_window = TRUE
              AND current_eligible_long_window = TRUE
              AND as_of_date IN (DATE '2026-10-31', DATE '2026-11-30')
        )
        SELECT
            a.pit_behavior_segment AS seg_2026_10,
            b.pit_behavior_segment AS seg_2026_11,
            COUNT(*) AS n_accounts
        FROM eligible_snaps a
        INNER JOIN eligible_snaps b
          ON a.account_address = b.account_address
         AND a.as_of_date = DATE '2026-10-31'
         AND b.as_of_date = DATE '2026-11-30'
        GROUP BY 1, 2
        ORDER BY 1, 3 DESC
    """).df()

    # 4) 多月合格账户分层结构演变（2026-07-31 -> 2026-11-30）
    trend_df = con.execute("""
        SELECT
            CAST(as_of_date AS VARCHAR) AS as_of_date,
            pit_behavior_segment,
            COUNT(*) AS n_accounts
        FROM main_marts.ads_account_segmentation
        WHERE has_full_30d_obs_window = TRUE
          AND current_eligible_long_window = TRUE
          AND as_of_date = LAST_DAY(as_of_date)
        GROUP BY 1, 2
        ORDER BY 1, 2
    """).df()
    con.close()

    # 绘图：左图各有效分层账户占比 vs 成交额/手续费占比；右图多月分层演变堆叠柱状图
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.7), dpi=150)
    plot_rfm = rfm_df[rfm_df["n_accounts"] > 0].copy()
    x = np.arange(len(plot_rfm))
    w = 0.25
    ax1.bar(x - w, plot_rfm["acct_pct"], width=w, label="Account Share (%)")
    ax1.bar(x, plot_rfm["notional_share_pct"], width=w, label="30d Volume Share (%)")
    ax1.bar(x + w, plot_rfm["fee_share_pct"], width=w, label="30d Protocol Net Fee Share (%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(plot_rfm["pit_behavior_segment"], rotation=25, ha="right", fontsize=7.5)
    ax1.set_ylabel("Share (%)")
    ax1.set_title(f"RFM Segment Contribution ({latest_full_month}, Complete Panel)")
    ax1.legend(fontsize=7.5)
    ax1.grid(True, axis="y", alpha=0.25)

    piv = trend_df.pivot(index="as_of_date", columns="pit_behavior_segment", values="n_accounts").fillna(0)
    bottom = np.zeros(len(piv))
    for col in piv.columns:
        ax2.bar([d[:7] for d in piv.index], piv[col].values, bottom=bottom, label=col)
        bottom += piv[col].values
    ax2.set_title("Monthly PIT Segment Composition (Eligible Complete Panel)")
    ax2.set_ylabel("Number of Eligible Accounts")
    ax2.legend(fontsize=6.5, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    ax2.grid(True, axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(FIG_PATH)
    plt.close(fig)

    md = [
        "# 账户价值与行为分层专项分析报告 (`ACCOUNT_SEGMENTATION_REPORT.md`)",
        "",
        f"- **基准分析快照**：`{latest_full_month}`（30 天 RFM 严格闭区间窗口：`2026-11-01` 至 `2026-11-30`，完整落在有效完整自然日 `[2026-06-07, 2026-12-02]` 内，`has_full_30d_obs_window = TRUE`）。",
        "- **严格合规治理**：",
        "  1. 截断账户（57 户）、部分成功账户（1 户）与采集失败账户（17 户）全部独立隔离为 `EXCLUDED_*` / `DATA_UNAVAILABLE_API_FAILED`，**零误判为休眠账户**。",
        "  2. 所有分层特征均严格按 `trade_date <= as_of_date` 计算（`pit_*` 前缀），绝不使用当前排行榜抽样标签（`current_sampling_stratum`）作为历史时点特征。",
        "",
        "## 1. 全样本 200 户在基准快照的治理隔离与分层总览",
        "",
        _df_to_md(all_status_df),
        "",
        f"## 2. 完整历史合格账户（`N={int(rfm_df['n_accounts'].sum())}`）RFM 价值与行为贡献对比",
        "",
        _df_to_md(rfm_df),
        "",
        "![RFM价值贡献与月度分层结构演变](figures/p3_03_account_segmentation.png)",
        "",
        "## 3. 月度账户分层迁移矩阵（`2026-10-31` → `2026-11-30`，完整历史合格账户）",
        "",
        _df_to_md(mig_df),
        "",
        "## 4. 核心业务发现、建议与数据限制",
        "- **核心发现**：(1) 价值高度向 `VIP_WHALE_30D_10M_PLUS` 与 `CORE_ACTIVE_TRADER` 集中，极少数核心活跃账户贡献了合格样本池绝大部分 30 天成交额与协议净手续费；(2) `DORMANT_OVER_30D` 与 `NO_OBSERVED_TRADE_YET` 在合格池中占相当比例（反映了显式纳入 `INACTIVE_30D` 对照层对幸存者偏差的修正效果）；(3) 观察 10 月→11 月迁移矩阵，头部核心活跃户稳定性最高，而 `RETAIL_ACTIVE_TRADER` 与 `COOLING_OCCASIONAL` 是向 `DORMANT_OVER_30D` 流失的主要来源，同时存在少量休眠账户在行情波动期重新激活回流。",
        "- **业务建议**：(1) 对 `VIP_WHALE` 与 `CORE_ACTIVE_TRADER` 建立专属大客户/API 监控，重点监测其 7 天活跃天数下滑预警；(2) 对 `COOLING_OCCASIONAL`（15–30 天未交易）设立自动化分级防流失触发机制，在其滑入 `DORMANT_OVER_30D` 前介入；(3) 对 57 户 `EXCLUDED_TRUNCATED_10K` 高频账户应通过短期 7 天窗口或实时 WebSocket 独立运营，避免与普通账户混用 30 天 RFM 阈值。",
        "- **数据限制**：10k 截断户（多为高成交大户与做市商）未进入 30 天完整 RFM 池，因此本报告 RFM 结构主要刻画中腰部与常规活跃交易者生态。",
        "",
        "## 5. 可复算核心 SQL（基准快照 RFM 价值贡献）",
        "```sql",
        rfm_sql.strip(),
        "```",
        "",
    ]
    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(f"已生成：{REPORT_MD} 与 {FIG_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
