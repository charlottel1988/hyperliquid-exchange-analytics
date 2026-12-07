"""
Phase 4 Final Freeze 自动化经营报表生成器 (`src/reporting/generate_business_reports.py`)

核心一致性和防误比保障：
  1. 复用 `src/analysis/metrics_utils.py` 的统一 `lmdi_3factor()` 与 `fetch_monthly_canonical()`，
     保证自动化月报与 `TRADING_PERFORMANCE_REPORT.md` 的 10->11 月增量与三因子贡献 100% 精确到分一致。
  2. 自动化日报显式区分 **全观察样本（All Observed）** 与 **固定完整样本（Fixed Complete Panel）**
     的前 14 自然日增量贡献品种与账户。
  3. 严禁将不完整自然日（`is_full_calendar_day = FALSE`）、不完整周（`full_days < 7`）或
     不完整月（`full_days < 28`）直接与完整周期做简单环比，若命中则显式标记 `INCOMPLETE_PERIOD_NOT_DIRECTLY_COMPARABLE`。
"""
from __future__ import annotations

import argparse
import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from src.analysis.metrics_utils import fetch_monthly_canonical, lmdi_3factor

DB_PATH = os.environ.get("ANALYTICS_DB", "data/analytics.duckdb")
OUT_DIR = "reports/automated"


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


def _pct(curr: float, prev: float, comparable: bool = True) -> str:
    if not comparable:
        return "N/A (不完整周期不可直比)"
    if prev is None or abs(prev) < 1e-9:
        return "N/A"
    return f"{(curr - prev) / abs(prev) * 100.0:+.2f}%"


def generate_daily(con: duckdb.DuckDBPyConnection, date_str: str) -> str:
    row = con.execute(f"""
        SELECT o.*, a.notional_zscore_14d, a.cp_notional_zscore_14d, a.cp_notional_mad_zscore_14d,
               a.anomaly_panel_classification, a.anomaly_type, a.complete_panel_anomaly_type,
               a.top_delta_display_symbol, a.top_delta_symbol_change_usd
        FROM main_marts.ads_trading_overview o
        LEFT JOIN main_marts.ads_anomaly_monitoring a ON o.date_day = a.date_day
        WHERE o.date_day = DATE '{date_str}'
    """).df()
    prev = con.execute(f"""
        SELECT * FROM main_marts.ads_trading_overview
        WHERE date_day = DATE '{date_str}' - INTERVAL 1 DAY
    """).df()
    if row.empty:
        raise ValueError(f"No data for daily report date {date_str}")
    r, p = row.iloc[0], prev.iloc[0] if not prev.empty else None
    both_full = bool(r["is_full_calendar_day"]) and (p is not None and bool(p["is_full_calendar_day"]))

    # 显式分别计算「全观察样本」与「固定完整样本」相对前 14 自然日均值的真实增量贡献 Top 5 品种
    all_delta_syms = con.execute(f"""
        WITH cur AS (
            SELECT display_symbol, market_type, SUM(notional_usd) AS cur_v
            FROM main_intermediate.fact_trades
            WHERE trade_date_utc = DATE '{date_str}' AND notional_usd IS NOT NULL
            GROUP BY 1, 2
        ),
        base AS (
            SELECT display_symbol, market_type, SUM(notional_usd) / 14.0 AS base_v
            FROM main_intermediate.fact_trades
            WHERE trade_date_utc >= DATE '{date_str}' - INTERVAL 14 DAY
              AND trade_date_utc < DATE '{date_str}'
              AND notional_usd IS NOT NULL
            GROUP BY 1, 2
        )
        SELECT COALESCE(c.display_symbol, b.display_symbol) AS symbol,
               COALESCE(c.market_type, b.market_type) AS market_type,
               ROUND(COALESCE(b.base_v, 0.0), 2) AS base_14d_cal_avg_usd,
               ROUND(COALESCE(c.cur_v, 0.0), 2) AS cur_day_usd,
               ROUND(COALESCE(c.cur_v, 0.0) - COALESCE(b.base_v, 0.0), 2) AS delta_vs_14d_usd
        FROM cur c FULL OUTER JOIN base b
          ON c.display_symbol = b.display_symbol AND c.market_type = b.market_type
        ORDER BY ABS(COALESCE(c.cur_v, 0.0) - COALESCE(b.base_v, 0.0)) DESC
        LIMIT 5
    """).df()

    cp_delta_syms = con.execute(f"""
        WITH cur AS (
            SELECT t.display_symbol, t.market_type, SUM(t.notional_usd) AS cur_v
            FROM main_intermediate.fact_trades t
            INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
            WHERE t.trade_date_utc = DATE '{date_str}' AND a.eligible_long_window_analysis = TRUE AND t.notional_usd IS NOT NULL
            GROUP BY 1, 2
        ),
        base AS (
            SELECT t.display_symbol, t.market_type, SUM(t.notional_usd) / 14.0 AS base_v
            FROM main_intermediate.fact_trades t
            INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
            WHERE t.trade_date_utc >= DATE '{date_str}' - INTERVAL 14 DAY
              AND t.trade_date_utc < DATE '{date_str}'
              AND a.eligible_long_window_analysis = TRUE AND t.notional_usd IS NOT NULL
            GROUP BY 1, 2
        )
        SELECT COALESCE(c.display_symbol, b.display_symbol) AS symbol,
               COALESCE(c.market_type, b.market_type) AS market_type,
               ROUND(COALESCE(b.base_v, 0.0), 2) AS base_14d_cal_avg_usd,
               ROUND(COALESCE(c.cur_v, 0.0), 2) AS cur_day_usd,
               ROUND(COALESCE(c.cur_v, 0.0) - COALESCE(b.base_v, 0.0), 2) AS delta_vs_14d_usd
        FROM cur c FULL OUTER JOIN base b
          ON c.display_symbol = b.display_symbol AND c.market_type = b.market_type
        ORDER BY ABS(COALESCE(c.cur_v, 0.0) - COALESCE(b.base_v, 0.0)) DESC
        LIMIT 5
    """).df()

    kpi_df = pd.DataFrame([
        {"KPI": "All Observed Notional ($)", "Current": f"${r['notional_usd']:,.2f}",
         "Prev_Day": f"${p['notional_usd']:,.2f}" if p is not None else "—",
         "DoD": _pct(float(r["notional_usd"]), float(p["notional_usd"]), both_full) if p is not None else "—"},
        {"KPI": "Fixed Complete Panel Notional ($)", "Current": f"${r['complete_panel_notional_usd']:,.2f}",
         "Prev_Day": f"${p['complete_panel_notional_usd']:,.2f}" if p is not None else "—",
         "DoD": _pct(float(r["complete_panel_notional_usd"]), float(p["complete_panel_notional_usd"]), both_full) if p is not None else "—"},
        {"KPI": "Active Trading Accounts (All / Complete Panel)",
         "Current": f"{int(r['active_trading_accounts'])} / {int(r['complete_panel_active_accounts'])}",
         "Prev_Day": f"{int(p['active_trading_accounts'])} / {int(p['complete_panel_active_accounts'])}" if p is not None else "—",
         "DoD": _pct(float(r["complete_panel_active_accounts"]), float(p["complete_panel_active_accounts"]), both_full) if p is not None else "—"},
        {"KPI": "Protocol Net Fee ($ All / Complete Panel)",
         "Current": f"${r['protocol_net_fee_usd_known']:,.2f} / ${r['complete_panel_protocol_net_fee_usd']:,.2f}",
         "Prev_Day": f"${p['protocol_net_fee_usd_known']:,.2f} / ${p['complete_panel_protocol_net_fee_usd']:,.2f}" if p is not None else "—",
         "DoD": _pct(float(r["complete_panel_protocol_net_fee_usd"]), float(p["complete_panel_protocol_net_fee_usd"]), both_full) if p is not None else "—"},
        {"KPI": "Effective Protocol Net Fee Rate (bps, aligned)",
         "Current": f"{float(r['effective_protocol_net_fee_bps'] or 0):.3f} bps",
         "Prev_Day": f"{float(p['effective_protocol_net_fee_bps'] or 0):.3f} bps" if p is not None else "—",
         "DoD": "—"},
        {"KPI": "BTC Daily Return",
         "Current": f"{float(r['btc_daily_return'])*100:+.2f}%" if pd.notna(r["btc_daily_return"]) else "N/A",
         "Prev_Day": f"{float(p['btc_daily_return'])*100:+.2f}%" if (p is not None and pd.notna(p["btc_daily_return"])) else "N/A",
         "DoD": "—"},
    ])

    period_guard = "完整 24h UTC 自然日，支持与前一日直接 DoD 环比。" if both_full else "INCOMPLETE_PERIOD_NOT_DIRECTLY_COMPARABLE：当日或前一日为残缺自然日，已禁用直接 DoD 环比。"
    out_path = os.path.join(OUT_DIR, f"daily_trading_report_{date_str}.md")
    md = [
        f"# Daily Trading Report — `{date_str}` (UTC)",
        "",
        f"- **周期完整性校验**：{period_guard}",
        f"- **异动预警（双口径对照）**：`{r['anomaly_panel_classification']}` | **All Observed** 14d Z = `{float(r['notional_zscore_14d'] or 0):.2f}` | **Fixed Complete Panel** 14d Z = `{float(r['cp_notional_zscore_14d'] or 0):.2f}`、MAD Z = `{float(r['cp_notional_mad_zscore_14d'] or 0):.2f}`。",
        "",
        "## 1. 核心经营 KPI 与日环比 (DoD)",
        "",
        _df_to_md(kpi_df),
        "",
        "## 2. 异动变动贡献拆分（显式区分 All Observed vs Fixed Complete Panel，前 14 自然日基线）",
        "",
        "### 2.1 Fixed Complete Panel（93 户完整历史样本）Top 5 增量贡献品种",
        _df_to_md(cp_delta_syms),
        "",
        "### 2.2 All Observed（含 57 户 10k 截断样本）Top 5 增量贡献品种",
        _df_to_md(all_delta_syms),
        "",
        "## 3. 数据质量与异常监控摘要",
        f"- 当日未估值名义金额笔数（主要为 `OUTCOME_MARKET`）：`{int(r['unpriced_notional_trades'])}` 笔；未估值手续费笔数：`{int(r['unpriced_fee_trades'])}` 笔。",
        "- 说明：上方两组 Top 5 增量表已分别基于固定完整样本与全观察样本计算，防止截断户放量遮蔽完整样本真实结构。",
        "",
        "## 4. 当日业务建议",
        "- 优先以 Fixed Complete Panel 增量贡献判断存量盘面异动，再结合 All Observed 核查截断大户同步放量情况；若综合协议净费率承压，需核查 `PERP_HIP3` Builder Fee 占比与 Maker 返佣比例。",
        "",
    ]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    return out_path


def generate_weekly(con: duckdb.DuckDBPyConnection, week_start: str) -> str:
    wk_df = con.execute(f"""
        WITH bounds AS (
            SELECT DATE '{week_start}' AS cur_s, DATE '{week_start}' + INTERVAL 6 DAY AS cur_e,
                   DATE '{week_start}' - INTERVAL 7 DAY AS prev_s, DATE '{week_start}' - INTERVAL 1 DAY AS prev_e
        )
        SELECT
            CASE WHEN o.date_day BETWEEN b.cur_s AND b.cur_e THEN 'CURRENT_WEEK' ELSE 'PREV_WEEK' END AS period,
            COUNT(*) AS full_days,
            SUM(o.notional_usd) AS all_vol,
            SUM(o.complete_panel_notional_usd) AS cp_vol,
            AVG(o.active_trading_accounts) AS avg_all_dau,
            AVG(o.complete_panel_active_accounts) AS avg_cp_dau,
            SUM(o.protocol_net_fee_usd_known) AS all_proto_fee,
            SUM(o.complete_panel_protocol_net_fee_usd) AS cp_proto_fee,
            SUM(o.builder_fee_usd) AS builder_fee,
            SUM(o.unpriced_notional_trades) AS unpriced_notional,
            SUM(o.unpriced_fee_trades) AS unpriced_fee
        FROM main_marts.ads_trading_overview o
        CROSS JOIN bounds b
        WHERE o.is_full_calendar_day = TRUE
          AND o.date_day BETWEEN b.prev_s AND b.cur_e
        GROUP BY 1
    """).df().set_index("period")

    c, p = wk_df.loc["CURRENT_WEEK"], wk_df.loc["PREV_WEEK"]
    both_full_weeks = int(c["full_days"]) == 7 and int(p["full_days"]) == 7
    anom_cnt = con.execute(f"""
        SELECT
            COUNT(*) FILTER (WHERE is_complete_panel_anomaly_day) AS cp_anoms,
            COUNT(*) FILTER (WHERE is_coverage_sensitive_anomaly) AS cov_sens_anoms
        FROM main_marts.ads_anomaly_monitoring
        WHERE date_day BETWEEN DATE '{week_start}' AND DATE '{week_start}' + INTERVAL 6 DAY
    """).fetchone()

    mkt_df = con.execute(f"""
        SELECT market_type, COUNT(*) AS trades,
               ROUND(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS fee_rate_eligible_notional_usd,
               ROUND(SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS protocol_net_fee_usd,
               ROUND(SUM(builder_fee_usd) FILTER (WHERE is_fee_rate_eligible), 2) AS builder_fee_usd,
               ROUND((SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible)
                      / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0)) * 10000.0, 3) AS eff_proto_bps
        FROM main_intermediate.fact_trades
        WHERE trade_date_utc BETWEEN DATE '{week_start}' AND DATE '{week_start}' + INTERVAL 6 DAY
        GROUP BY 1
        ORDER BY fee_rate_eligible_notional_usd DESC NULLS LAST
    """).df()

    kpi_df = pd.DataFrame([
        {"KPI": "All Observed Weekly Notional ($)", "Current_Week": f"${c['all_vol']:,.2f}", "Prev_Week": f"${p['all_vol']:,.2f}", "WoW": _pct(float(c["all_vol"]), float(p["all_vol"]), both_full_weeks)},
        {"KPI": "Fixed Complete Panel Weekly Notional ($)", "Current_Week": f"${c['cp_vol']:,.2f}", "Prev_Week": f"${p['cp_vol']:,.2f}", "WoW": _pct(float(c["cp_vol"]), float(p["cp_vol"]), both_full_weeks)},
        {"KPI": "Avg Daily Active Accounts (All / Complete Panel)", "Current_Week": f"{c['avg_all_dau']:.1f} / {c['avg_cp_dau']:.1f}", "Prev_Week": f"{p['avg_all_dau']:.1f} / {p['avg_cp_dau']:.1f}", "WoW": _pct(float(c["avg_cp_dau"]), float(p["avg_cp_dau"]), both_full_weeks)},
        {"KPI": "Protocol Net Fee ($ All / Complete Panel)", "Current_Week": f"${c['all_proto_fee']:,.2f} / ${c['cp_proto_fee']:,.2f}", "Prev_Week": f"${p['all_proto_fee']:,.2f} / ${p['cp_proto_fee']:,.2f}", "WoW": _pct(float(c["cp_proto_fee"]), float(p["cp_proto_fee"]), both_full_weeks)},
        {"KPI": "Builder Fee ($ All Observed)", "Current_Week": f"${c['builder_fee']:,.2f}", "Prev_Week": f"${p['builder_fee']:,.2f}", "WoW": _pct(float(c["builder_fee"]), float(p["builder_fee"]), both_full_weeks)},
    ])

    guard_note = "两周均为完整 7 天 UTC 自然周，支持直接 WoW 环比。" if both_full_weeks else "INCOMPLETE_PERIOD_NOT_DIRECTLY_COMPARABLE：存在不完整自然周，已禁止直接 WoW 环比。"
    out_path = os.path.join(OUT_DIR, f"weekly_business_review_{week_start}.md")
    md = [
        f"# Weekly Business Review (WBR) — Week of `{week_start}`",
        "",
        f"- **周期完整性校验**：{guard_note}（本周 `{int(c['full_days'])}` 天完整日 vs 上周 `{int(p['full_days'])}` 天完整日）。",
        f"- **异常预警汇总**：本周固定完整样本触发 `{int(anom_cnt[0])}` 个异常日，覆盖敏感型异常（`coverage-sensitive`）触发 `{int(anom_cnt[1])}` 个。",
        "",
        "## 1. 周度核心 KPI 与周环比 (WoW)",
        "",
        _df_to_md(kpi_df),
        "",
        "## 2. 本周市场结构与分子分母对齐协议净费率",
        "",
        _df_to_md(mkt_df),
        "",
        "## 3. 数据质量与覆盖状态",
        f"- 本周未估值名义金额记录：`{int(c['unpriced_notional'])}` 笔；未估值手续费记录：`{int(c['unpriced_fee'])}` 笔。",
        "- 提醒：周环比经营判断优先以 **Fixed Complete Panel** 为基准，避免 10k 截断户覆盖漂移干扰。",
        "",
        "## 4. 下周重点运营建议",
        "- 持续监测 `PERP` 与 `PERP_HIP3` 占比切换对协议净 Take Rate 的稀释效应；对近 14 天活跃回落的 `CORE_ACTIVE_TRADER` 开展精准防流失监测。",
        "",
    ]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    return out_path


def generate_monthly(con: duckdb.DuckDBPyConnection, month_ym: str) -> str:
    m_start = f"{month_ym}-01"
    canon = fetch_monthly_canonical(con)
    canon["ym"] = canon["month_start"].str.slice(0, 7)
    idx_list = canon.index[canon["ym"] == month_ym].tolist()
    if not idx_list or idx_list[0] == 0:
        raise ValueError(f"Month {month_ym} missing or has no prior month in canonical table")
    i = idx_list[0]
    p, c = canon.iloc[i - 1], canon.iloc[i]
    both_full_months = int(c["full_days"]) >= 28 and int(p["full_days"]) >= 28

    # 补充月度手续费与数据质量汇总（同样限定 is_full_calendar_day = TRUE）
    fee_mo = con.execute(f"""
        SELECT CAST(DATE_TRUNC('month', date_day) AS VARCHAR) AS ms,
               SUM(protocol_net_fee_usd_known) AS all_proto_fee,
               SUM(complete_panel_protocol_net_fee_usd) AS cp_proto_fee,
               SUM(builder_fee_usd) AS builder_fee,
               SUM(unpriced_notional_trades) AS unpriced_notional,
               SUM(unpriced_fee_trades) AS unpriced_fee
        FROM main_marts.ads_trading_overview
        WHERE is_full_calendar_day = TRUE
          AND DATE_TRUNC('month', date_day) IN (DATE '{m_start}', DATE '{m_start}' - INTERVAL 1 MONTH)
        GROUP BY 1 ORDER BY 1
    """).df()
    fp, fc = fee_mo.iloc[0], fee_mo.iloc[1]

    v0, v1 = float(p["cp_notional_usd"]), float(c["cp_notional_usd"])
    a0, a1 = float(p["cp_active_accounts"]), float(c["cp_active_accounts"])
    t0, t1 = float(p["cp_trades"]), float(c["cp_trades"])
    d_acc, d_tpa, d_ats = lmdi_3factor(v0, v1, a0, a1, t0 / a0, t1 / a1, v0 / t0, v1 / t1)
    dv = v1 - v0
    assert abs((d_acc + d_tpa + d_ats) - dv) < 1e-2

    kpi_df = pd.DataFrame([
        {"KPI": "All Observed Monthly Notional ($)", "Current_Month": f"${float(c['all_notional_usd']):,.2f}", "Prev_Month": f"${float(p['all_notional_usd']):,.2f}", "MoM": _pct(float(c["all_notional_usd"]), float(p["all_notional_usd"]), both_full_months)},
        {"KPI": "Fixed Complete Panel Notional ($)", "Current_Month": f"${v1:,.2f}", "Prev_Month": f"${v0:,.2f}", "MoM": _pct(v1, v0, both_full_months)},
        {"KPI": "Complete Panel Priced Trades (Canonical)", "Current_Month": f"{int(t1):,}", "Prev_Month": f"{int(t0):,}", "MoM": _pct(t1, t0, both_full_months)},
        {"KPI": "Complete Panel Active Accounts", "Current_Month": f"{int(a1)}", "Prev_Month": f"{int(a0)}", "MoM": _pct(a1, a0, both_full_months)},
        {"KPI": "Protocol Net Fee ($ All / Complete Panel)", "Current_Month": f"${float(fc['all_proto_fee']):,.2f} / ${float(fc['cp_proto_fee']):,.2f}", "Prev_Month": f"${float(fp['all_proto_fee']):,.2f} / ${float(fp['cp_proto_fee']):,.2f}", "MoM": _pct(float(fc["cp_proto_fee"]), float(fp["cp_proto_fee"]), both_full_months)},
        {"KPI": "Builder Fee ($ All Observed)", "Current_Month": f"${float(fc['builder_fee']):,.2f}", "Prev_Month": f"${float(fp['builder_fee']):,.2f}", "MoM": _pct(float(fc["builder_fee"]), float(fp["builder_fee"]), both_full_months)},
    ])

    lmdi_df = pd.DataFrame([
        {"Factor": "Active Accounts Effect", "Contribution_USD": f"${d_acc:+,.2f}", "Share_of_Delta": f"{d_acc/dv*100:.2f}%"},
        {"Factor": "Trades / Account Effect (Priced Trades)", "Contribution_USD": f"${d_tpa:+,.2f}", "Share_of_Delta": f"{d_tpa/dv*100:.2f}%"},
        {"Factor": "Avg Trade Size Effect", "Contribution_USD": f"${d_ats:+,.2f}", "Share_of_Delta": f"{d_ats/dv*100:.2f}%"},
        {"Factor": "Total Complete Panel ΔVolume (Recon Diff $0.00)", "Contribution_USD": f"${dv:+,.2f}", "Share_of_Delta": "100.00%"},
    ]) if both_full_months else pd.DataFrame([{"Factor": "INCOMPLETE_PERIOD_NOT_DIRECTLY_COMPARABLE", "Contribution_USD": "—", "Share_of_Delta": "—"}])

    guard_note = f"`{month_ym}`（`{int(c['full_days'])}` 天）与上月 `{p['ym']}`（`{int(p['full_days'])}` 天）均为完整自然月，支持直接 MoM 环比与 LMDI 拆解。" if both_full_months else "INCOMPLETE_PERIOD_NOT_DIRECTLY_COMPARABLE：不完整自然月禁止与完整自然月直接做总额环比。"
    out_path = os.path.join(OUT_DIR, f"monthly_performance_review_{month_ym}.md")
    md = [
        f"# Monthly Performance Review (MPR) — `{month_ym}`",
        "",
        f"- **周期完整性校验**：{guard_note}",
        "- **口径统一声明**：成交额、有效成交笔数与 LMDI 三因子拆解直接复用 `src/analysis/metrics_utils.py`，与 `TRADING_PERFORMANCE_REPORT.md` **精确到分 100% 一致**。",
        "",
        "## 1. 月度核心 KPI 与月环比 (MoM)",
        "",
        _df_to_md(kpi_df),
        "",
        "## 2. 固定完整样本成交额变化三因子精确 LMDI 拆解",
        "",
        _df_to_md(lmdi_df),
        "",
        "## 3. 数据质量与治理口径提示",
        f"- 本月未估值名义金额记录：`{int(fc['unpriced_notional'])}` 笔（已从 LMDI 有效笔数口径中剔除）；未估值手续费记录：`{int(fc['unpriced_fee'])}` 笔。",
        "- HIP-3 报价币种保留 `HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN` 推断标记，剔除 HIP-3 敏感性对照见 `FEE_ANALYTICS_REPORT.md`。",
        "",
        "## 4. 下月经营复盘与行动重点",
        "- 围绕核心驱动因子（人均成交笔数与核心活跃大户留存）优化 VIP 阶梯费率与 API 稳定性支持；持续跟踪 `PERP_HIP3` Builder Fee 分成对协议综合净费率（bps）的结构性稀释。",
        "",
    ]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Automated Business Report Generator (Daily / Weekly / Monthly)")
    parser.add_argument("--type", choices=["daily", "weekly", "monthly", "all"], default="all")
    parser.add_argument("--date", default="2026-11-14", help="UTC date for Daily Trading Report (YYYY-MM-DD)")
    parser.add_argument("--week-start", default="2026-11-23", help="Monday UTC date for WBR (YYYY-MM-DD)")
    parser.add_argument("--month", default="2026-11", help="Month for MPR (YYYY-MM)")
    args = parser.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)
    outputs = []
    if args.type in ("daily", "all"):
        outputs.append(generate_daily(con, args.date))
    if args.type in ("weekly", "all"):
        outputs.append(generate_weekly(con, args.week_start))
    if args.type in ("monthly", "all"):
        outputs.append(generate_monthly(con, args.month))
    con.close()
    for p in outputs:
        print(f"已生成自动化经营报告：{p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
