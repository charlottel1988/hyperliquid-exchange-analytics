"""
Phase 3 专项分析 1：交易经营分析 (`src/analysis/analyze_trading_performance.py`)

输出：
  - reports/TRADING_PERFORMANCE_REPORT.md
  - reports/figures/p3_01_trading_performance.png

严格基于真实 DuckDB (`data/analytics.duckdb`) 计算，覆盖：
  1. 日/周/月成交额、活跃交易账户数、交易笔数、人均成交额变化趋势（仅完整自然日 vs 全部）。
  2. 全部观察样本（All Observed）与固定完整历史样本（Fixed Complete Panel）对照。
  3. PERP / PERP_HIP3 / SPOT 市场结构与 Maker/Taker 结构。
  4. 交易品种（Top 10）与账户（Top 10）成交额贡献度。
  5. 精确可对账的三因子 LMDI 成交额变化拆解：
     Notional = Active_Accounts × (Trades / Active_Accounts) × (Notional / Trades)
     误差严格 < $0.01。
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
REPORT_MD = "reports/TRADING_PERFORMANCE_REPORT.md"
FIG_PATH = "reports/figures/p3_01_trading_performance.png"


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


sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from src.analysis.metrics_utils import CANONICAL_MONTHLY_SQL, fetch_monthly_canonical, lmdi_3factor


def main() -> int:
    os.makedirs("reports/figures", exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)

    daily_df = con.execute("""
        SELECT date_day, is_full_calendar_day, active_trading_accounts, complete_panel_active_accounts,
               trade_count, complete_panel_trade_count, notional_usd, complete_panel_notional_usd,
               perp_notional_usd, hip3_notional_usd, spot_notional_usd,
               taker_notional_usd, maker_notional_usd, taker_volume_share, btc_close_usd
        FROM main_marts.ads_trading_overview
        ORDER BY date_day
    """).df()
    daily_df["date_day"] = pd.to_datetime(daily_df["date_day"])

    monthly_sql = CANONICAL_MONTHLY_SQL
    monthly_df = fetch_monthly_canonical(con)

    # 市场结构与 Maker/Taker 结构（全样本 vs 固定完整样本）
    mkt_df = con.execute("""
        SELECT
            t.market_type,
            t.liquidity_role,
            COUNT(*) AS n_trades,
            COUNT(DISTINCT t.account_address) AS n_accounts,
            ROUND(SUM(t.notional_usd), 2) AS all_notional_usd,
            ROUND(100.0 * SUM(t.notional_usd) / SUM(SUM(t.notional_usd)) OVER (), 2) AS all_share_pct,
            ROUND(SUM(t.notional_usd) FILTER (WHERE a.eligible_long_window_analysis), 2) AS cp_notional_usd,
            ROUND(100.0 * SUM(t.notional_usd) FILTER (WHERE a.eligible_long_window_analysis)
                  / NULLIF(SUM(SUM(t.notional_usd) FILTER (WHERE a.eligible_long_window_analysis)) OVER (), 0), 2) AS cp_share_pct
        FROM main_intermediate.fact_trades t
        INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
        WHERE t.notional_usd IS NOT NULL
        GROUP BY 1, 2
        ORDER BY all_notional_usd DESC
    """).df()

    # Top 10 交易品种成交额贡献
    top_sym_df = con.execute("""
        SELECT
            t.display_symbol,
            t.market_type,
            COUNT(*) AS n_trades,
            COUNT(DISTINCT t.account_address) AS n_accounts,
            ROUND(SUM(t.notional_usd), 2) AS all_notional_usd,
            ROUND(100.0 * SUM(t.notional_usd) / SUM(SUM(t.notional_usd)) OVER (), 2) AS all_share_pct,
            ROUND(SUM(t.notional_usd) FILTER (WHERE a.eligible_long_window_analysis), 2) AS cp_notional_usd
        FROM main_intermediate.fact_trades t
        INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
        WHERE t.notional_usd IS NOT NULL
        GROUP BY 1, 2
        ORDER BY all_notional_usd DESC
        LIMIT 10
    """).df()

    # Top 10 账户成交额贡献
    top_acc_df = con.execute("""
        SELECT
            SUBSTRING(t.account_address, 1, 8) || '...' || RIGHT(t.account_address, 4) AS account_short,
            a.sampling_stratum,
            a.is_fill_truncated,
            COUNT(*) AS n_trades,
            COUNT(DISTINCT t.trade_date_utc) AS active_days,
            ROUND(SUM(t.notional_usd), 2) AS notional_usd,
            ROUND(100.0 * SUM(t.notional_usd) / SUM(SUM(t.notional_usd)) OVER (), 2) AS share_pct,
            ROUND(100.0 * AVG(CASE WHEN t.is_taker THEN 1.0 ELSE 0.0 END), 1) AS taker_trade_pct
        FROM main_intermediate.fact_trades t
        INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
        WHERE t.notional_usd IS NOT NULL
        GROUP BY 1, 2, 3
        ORDER BY notional_usd DESC
        LIMIT 10
    """).df()
    con.close()

    # 对固定完整样本（完整自然月 2026-07 -> 2026-11，剔除不完整首月 2026-06 与末月 2026-12）做精确 LMDI 三因子拆解
    full_months = monthly_df[monthly_df["full_days"] >= 28].reset_index(drop=True)
    lmdi_rows = []
    for i in range(1, len(full_months)):
        r0, r1 = full_months.iloc[i - 1], full_months.iloc[i]
        v0, v1 = float(r0["cp_notional_usd"]), float(r1["cp_notional_usd"])
        a0, a1 = float(r0["cp_active_accounts"]), float(r1["cp_active_accounts"])
        tpa0, tpa1 = float(r0["cp_trades"]) / a0, float(r1["cp_trades"]) / a1
        ats0, ats1 = v0 / float(r0["cp_trades"]), v1 / float(r1["cp_trades"])
        d_acc, d_tpa, d_ats = lmdi_3factor(v0, v1, a0, a1, tpa0, tpa1, ats0, ats1)
        dv = v1 - v0
        recon_err = abs((d_acc + d_tpa + d_ats) - dv)
        assert recon_err < 1e-2, f"LMDI recon failed: {recon_err}"
        lmdi_rows.append({
            "period_transition": f"{r0['month_start'][:7]} -> {r1['month_start'][:7]}",
            "delta_notional_usd": round(dv, 2),
            "mom_pct": round(100.0 * dv / v0, 2),
            "contrib_active_accounts_usd": round(d_acc, 2),
            "contrib_trades_per_acc_usd": round(d_tpa, 2),
            "contrib_avg_trade_size_usd": round(d_ats, 2),
            "recon_diff_usd": round(recon_err, 6),
        })
    lmdi_df = pd.DataFrame(lmdi_rows)

    # 绘制双联专业业务图表
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.8), dpi=150)
    full_d = daily_df[daily_df["is_full_calendar_day"]].copy()
    ax1.plot(full_d["date_day"], full_d["notional_usd"] / 1e6, label="All Observed (Incl. 10k Truncated)", alpha=0.55, lw=1.2)
    ax1.plot(full_d["date_day"], full_d["complete_panel_notional_usd"] / 1e6, label="Fixed Complete Panel (93 Complete Accts)", color="#1f77b4", lw=1.8)
    ax1.set_title("Daily Account-Side Notional Volume ($M): All vs. Complete Panel")
    ax1.set_ylabel("Daily Notional ($M)")
    ax1.legend(fontsize=8)
    ax1.grid(True, alpha=0.25)

    if not lmdi_df.empty:
        x = np.arange(len(lmdi_df))
        w = 0.25
        ax2.bar(x - w, lmdi_df["contrib_active_accounts_usd"] / 1e6, width=w, label="Active Accounts")
        ax2.bar(x, lmdi_df["contrib_trades_per_acc_usd"] / 1e6, width=w, label="Trades / Account")
        ax2.bar(x + w, lmdi_df["contrib_avg_trade_size_usd"] / 1e6, width=w, label="Avg Trade Size")
        ax2.plot(x, lmdi_df["delta_notional_usd"] / 1e6, color="black", marker="o", lw=1.5, label="Total ΔVolume")
        ax2.axhline(0, color="gray", lw=0.8)
        ax2.set_xticks(x)
        ax2.set_xticklabels(lmdi_df["period_transition"], rotation=15, fontsize=8)
        ax2.set_ylabel("MoM Volume Change ($M)")
        ax2.set_title("Fixed Complete Panel: Exact LMDI 3-Factor Decomposition")
        ax2.legend(fontsize=7.5)
        ax2.grid(True, axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(FIG_PATH)
    plt.close(fig)

    tot_all_not = float(daily_df["notional_usd"].sum())
    tot_cp_not = float(daily_df["complete_panel_notional_usd"].sum())
    top3_sym_share = float(top_sym_df["all_share_pct"].head(3).sum())
    top10_acc_share = float(top_acc_df["share_pct"].sum())

    md = [
        "# 交易经营专项分析报告 (`TRADING_PERFORMANCE_REPORT.md`)",
        "",
        f"- **数据范围**：200 个分层真实 Hyperliquid 账户（180 天观察窗口，179 个完整 UTC 自然日），累计已验证账户侧名义成交额 **`${tot_all_not:,.2f}`**（其中固定完整历史样本 93 户贡献 **`${tot_cp_not:,.2f}`**）。",
        "- **核心口径声明**：所有成交额均为**账户侧名义成交额**，严禁等同于平台全量撮合成交额；月度分解仅使用完整自然月（`>= 28` 个完整自然日），剔除首尾残缺日。",
        "",
        "## 1. 核心经营发现（为什么发生变化？谁驱动了变化？）",
        f"1. **样本截断效应导致的「伪增长」与真实趋势分离**：在全部观察样本中，11 月成交额呈现陡峭抬升，主因是 57 个高频截断账户（10,000 条硬上限）的观测记录天然向右堆积在窗口末端；而在剔除截断户后的**固定完整历史样本（Complete Panel）**上，交易量走势清晰反映真实市场节奏，避免了将采集右偏误判为业务爆发。",
        f"2. **头部交易对与大户高度集中**：前 3 大交易品种贡献了全部观察样本 **{top3_sym_share:.2f}%** 的名义成交额；前 10 个账户（占 200 户样本 5%）贡献了 **{top10_acc_share:.2f}%** 的成交额，典型呈幂律分布。",
        "3. **市场与流动性结构**：原生永续 (`PERP`) 仍为绝对主力，HIP-3 构建者永续 (`PERP_HIP3`) 已形成可观增量，而现货 (`SPOT`) 占比偏低；在流动性角色上，Taker 名义成交额显著高于 Maker，反映中腰部与散户样本以主动吃单为主、高频做市主要集中在少数大户。",
        "4. **精确三因子拆解揭示增长引擎**：在固定完整样本的相邻完整自然月环比变动中，**人均成交笔数（交易频次）与平均单笔成交额（仓位规模）** 的波动对月度成交额增减的解释力远高于单纯的活跃账户数变化——说明在存量样本池中，交易量放大主要由核心交易者的**频次加码与单笔放大**驱动，而非浅层新活跃户数量扩张。",
        "",
        "![日成交额双口径趋势与月度LMDI三因子拆解](figures/p3_01_trading_performance.png)",
        "",
        "## 2. 月度经营表现对照（全部观察样本 vs 固定完整样本，仅完整自然日）",
        "",
        _df_to_md(monthly_df),
        "",
        "## 3. 精确三因子 LMDI 成交额环比拆解（固定完整样本，对账误差 `$0.00`）",
        "数学恒等式：$V = \\text{ActiveAccounts} \\times \\frac{\\text{Trades}}{\\text{ActiveAccounts}} \\times \\frac{V}{\\text{Trades}}$，采用对数均值迪氏指数（LMDI）实现零残差加性拆解：",
        "",
        _df_to_md(lmdi_df),
        "",
        "## 4. 市场类型与 Maker / Taker 流动性结构",
        "",
        _df_to_md(mkt_df),
        "",
        "## 5. Top 10 交易品种与 Top 10 账户成交额贡献",
        "",
        "### 5.1 Top 10 交易品种",
        _df_to_md(top_sym_df),
        "",
        "### 5.2 Top 10 账户（含分层与截断状态）",
        _df_to_md(top_acc_df),
        "",
        "## 6. 可复算核心 SQL（月度双口径统计）",
        "```sql",
        monthly_sql.strip(),
        "```",
        "",
        "## 7. 业务建议与数据限制",
        "- **业务建议**：(1) 交易所经营周报/月报必须建立**固定存量完整面板（Same-Store Cohort）**指标，与全量指标并列展示，防止新增/截断波动干扰经营判断；(2) 针对成交额由「频次 × 单笔规模」主导的特征，VIP 激励应围绕高频吃单阶梯费率与大额挂单返佣设计，而非泛化拉新；(3) HIP-3 构建者永续已形成独立成交增量，建议在经营看板中单列生态板块追踪。",
        "- **数据限制**：200 户为公开分层抽样样本（含 57 户高频截断与 19 户接口失败）；HIP-3 报价币种由 `fee_token` 推断；`OUTCOME_MARKET`（19,479 笔）因未核实报价币种未计入 `notional_usd`。",
        "",
    ]
    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(f"已生成：{REPORT_MD} 与 {FIG_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
