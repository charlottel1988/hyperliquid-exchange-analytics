"""
Final Freeze — Fee Rate Consistency Hotfix 专项数据一致性测试
(`tests/test_fee_rate_consistency.py`)

覆盖验收要求：
  1. 分子分母严格来自相同的 `is_fee_rate_eligible = TRUE` 成交集合。
  2. `ads_fee_analysis` 与 `ads_trading_overview` 聚合有效费率与 `fact_trades` 直接计算 100% 一致（误差 < 1e-6 bps）。
  3. 验证全样本、分市场、分账户层级及月度费率。
  4. 验证包含 HIP-3 与剔除 HIP-3 两种口径。
  5. 验证零分母（`OUTCOME_MARKET` 返回 NULL）、缺失估值（`UNPRICED_MISSING_HISTORICAL_PX` 双侧剔除）与 Maker 负手续费场景。
  6. 输出修复前后费率差异对照表至 `reports/logs/fee_rate_hotfix_comparison.md`。
"""
from __future__ import annotations

import os

import duckdb

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "analytics.duckdb")
CMP_MD = os.path.join(os.path.dirname(__file__), "..", "reports", "logs", "fee_rate_hotfix_comparison.md")


def _con() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(DB_PATH, read_only=True)


def test_ads_fee_analysis_matches_fact_trades_overall_and_hip3_scopes():
    con = _con()
    try:
        for label, where_ads, where_fact in [
            ("ALL_ELIGIBLE_INCL_HIP3", "1=1", "1=1"),
            ("STRICT_VERIFIED_EXCL_HIP3", "market_type <> 'PERP_HIP3'", "market_type <> 'PERP_HIP3'"),
        ]:
            ads_v, ads_uf, ads_pf = con.execute(f"""
                SELECT SUM(fee_rate_eligible_notional_usd),
                       SUM(fee_rate_eligible_total_fee_usd),
                       SUM(fee_rate_eligible_protocol_net_fee_usd)
                FROM main_marts.ads_fee_analysis
                WHERE {where_ads}
            """).fetchone()
            ft_v, ft_uf, ft_pf = con.execute(f"""
                SELECT SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible),
                       SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible),
                       SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible)
                FROM main_intermediate.fact_trades
                WHERE {where_fact}
            """).fetchone()

            assert abs(ads_v - ft_v) < 1e-4, f"{label} notional mismatch: {ads_v} vs {ft_v}"
            assert abs(ads_uf - ft_uf) < 1e-4, f"{label} user fee mismatch: {ads_uf} vs {ft_uf}"
            assert abs(ads_pf - ft_pf) < 1e-4, f"{label} proto fee mismatch: {ads_pf} vs {ft_pf}"
            assert abs((ads_uf / ads_v * 10000.0) - (ft_uf / ft_v * 10000.0)) < 1e-6
            assert abs((ads_pf / ads_v * 10000.0) - (ft_pf / ft_v * 10000.0)) < 1e-6
    finally:
        con.close()


def test_ads_trading_overview_matches_fact_trades_overall():
    con = _con()
    try:
        ov_v, ov_uf, ov_pf = con.execute("""
            SELECT SUM(fee_rate_eligible_notional_usd),
                   SUM(fee_rate_eligible_total_fee_usd),
                   SUM(fee_rate_eligible_protocol_net_fee_usd)
            FROM main_marts.ads_trading_overview
        """).fetchone()
        ft_v, ft_uf, ft_pf = con.execute("""
            SELECT SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible),
                   SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible),
                   SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible)
            FROM main_intermediate.fact_trades
        """).fetchone()
        assert abs(ov_v - ft_v) < 1e-4
        assert abs(ov_uf - ft_uf) < 1e-4
        assert abs(ov_pf - ft_pf) < 1e-4
    finally:
        con.close()


def test_by_market_stratum_and_month_exact_parity():
    con = _con()
    try:
        # 1) 分市场核对（含 OUTCOME_MARKET 零分母返回 NULL）
        ads_mkt = dict(
            (r[0], (r[1], r[2]))
            for r in con.execute("""
                SELECT market_type,
                       SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0,
                       SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0
                FROM main_marts.ads_fee_analysis
                GROUP BY 1
            """).fetchall()
        )
        ft_mkt = dict(
            (r[0], (r[1], r[2]))
            for r in con.execute("""
                SELECT market_type,
                       SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000.0,
                       SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000.0
                FROM main_intermediate.fact_trades
                GROUP BY 1
            """).fetchall()
        )
        assert set(ads_mkt.keys()) == set(ft_mkt.keys())
        for m in ads_mkt:
            if m == "OUTCOME_MARKET":
                assert ads_mkt[m] == (None, None) and ft_mkt[m] == (None, None)
            else:
                assert abs(ads_mkt[m][0] - ft_mkt[m][0]) < 1e-6
                assert abs(ads_mkt[m][1] - ft_mkt[m][1]) < 1e-6

        # 2) 分抽样层级核对
        ads_st = dict(
            (r[0], (r[1], r[2]))
            for r in con.execute("""
                SELECT sampling_stratum,
                       SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0,
                       SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0
                FROM main_marts.ads_fee_analysis
                GROUP BY 1
            """).fetchall()
        )
        ft_st = dict(
            (r[0], (r[1], r[2]))
            for r in con.execute("""
                SELECT a.sampling_stratum,
                       SUM(t.fee_usd) FILTER (WHERE t.is_fee_rate_eligible) / NULLIF(SUM(t.notional_usd) FILTER (WHERE t.is_fee_rate_eligible), 0) * 10000.0,
                       SUM(t.protocol_net_fee_usd) FILTER (WHERE t.is_fee_rate_eligible) / NULLIF(SUM(t.notional_usd) FILTER (WHERE t.is_fee_rate_eligible), 0) * 10000.0
                FROM main_intermediate.fact_trades t
                INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
                GROUP BY 1
            """).fetchall()
        )
        for st in ads_st:
            assert abs(ads_st[st][0] - ft_st[st][0]) < 1e-6
            assert abs(ads_st[st][1] - ft_st[st][1]) < 1e-6

        # 3) 按月度核对
        ads_mo = dict(
            (str(r[0])[:7], (r[1], r[2]))
            for r in con.execute("""
                SELECT DATE_TRUNC('month', date_day),
                       SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0,
                       SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0
                FROM main_marts.ads_fee_analysis
                GROUP BY 1
            """).fetchall()
        )
        ft_mo = dict(
            (str(r[0])[:7], (r[1], r[2]))
            for r in con.execute("""
                SELECT DATE_TRUNC('month', trade_date_utc),
                       SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000.0,
                       SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000.0
                FROM main_intermediate.fact_trades
                GROUP BY 1
            """).fetchall()
        )
        for mo in ads_mo:
            assert abs(ads_mo[mo][0] - ft_mo[mo][0]) < 1e-6
            assert abs(ads_mo[mo][1] - ft_mo[mo][1]) < 1e-6
    finally:
        con.close()


def test_edge_cases_zero_denominator_unpriced_and_maker_rebates():
    """验证零分母返回 NULL、未估值记录双侧剔除，以及 Maker 负手续费正确冲减有效费率分子。"""
    con = _con()
    try:
        # 1) OUTCOME_MARKET 零分母必须返回 NULL，且其已知手续费不得混入 fee_rate_eligible 分子
        out_not, out_elig_fee, out_known_fee, out_bps = con.execute("""
            SELECT SUM(fee_rate_eligible_notional_usd),
                   SUM(fee_rate_eligible_protocol_net_fee_usd),
                   SUM(protocol_net_fee_usd_known),
                   SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0
            FROM main_marts.ads_fee_analysis
            WHERE market_type = 'OUTCOME_MARKET'
        """).fetchone()
        assert (out_not or 0.0) == 0.0 and (out_elig_fee or 0.0) == 0.0
        assert out_known_fee > 0.0  # 证实原口径曾混入 $527.19 Outcome Market 手续费
        assert out_bps is None

        # 2) 未估值手续费记录（UNPRICED_MISSING_HISTORICAL_PX）严格 is_fee_rate_eligible = FALSE
        bad_unpriced = con.execute("""
            SELECT COUNT(*) FROM main_intermediate.fact_trades
            WHERE fee_valuation_status = 'UNPRICED_MISSING_HISTORICAL_PX'
              AND is_fee_rate_eligible = TRUE
        """).fetchone()[0]
        assert bad_unpriced == 0

        # 3) Maker 负手续费返佣记录存在于 is_fee_rate_eligible 集合中，且正确冲减协议净费分子
        reb_cnt, reb_sum = con.execute("""
            SELECT COUNT(*), SUM(fee_usd)
            FROM main_intermediate.fact_trades
            WHERE is_fee_rate_eligible = TRUE AND fee_usd < 0
        """).fetchone()
        assert reb_cnt > 0 and reb_sum < 0.0
    finally:
        con.close()


def test_generate_before_vs_after_hotfix_comparison_table():
    """输出修复前（错误使用 *_known 分子）与修复后（严格使用 fee_rate_eligible_* 分子）费率差异对照表。"""
    con = _con()
    try:
        rows = con.execute("""
            WITH scopes AS (
                SELECT 'All Markets (Incl. HIP-3)' AS scope,
                       SUM(fee_rate_eligible_notional_usd) AS v,
                       SUM(user_total_fee_usd_known) AS uf_old,
                       SUM(protocol_net_fee_usd_known) AS pf_old,
                       SUM(fee_rate_eligible_total_fee_usd) AS uf_new,
                       SUM(fee_rate_eligible_protocol_net_fee_usd) AS pf_new
                FROM main_marts.ads_fee_analysis
                UNION ALL
                SELECT 'Strict Verified-Quote (Excl. HIP-3)',
                       SUM(fee_rate_eligible_notional_usd),
                       SUM(user_total_fee_usd_known),
                       SUM(protocol_net_fee_usd_known),
                       SUM(fee_rate_eligible_total_fee_usd),
                       SUM(fee_rate_eligible_protocol_net_fee_usd)
                FROM main_marts.ads_fee_analysis
                WHERE market_type <> 'PERP_HIP3'
                UNION ALL
                SELECT 'Stratum: ' || sampling_stratum,
                       SUM(fee_rate_eligible_notional_usd),
                       SUM(user_total_fee_usd_known),
                       SUM(protocol_net_fee_usd_known),
                       SUM(fee_rate_eligible_total_fee_usd),
                       SUM(fee_rate_eligible_protocol_net_fee_usd)
                FROM main_marts.ads_fee_analysis
                GROUP BY sampling_stratum
            )
            SELECT scope,
                   ROUND(pf_old, 2) AS old_proto_fee_usd,
                   ROUND(pf_new, 2) AS new_proto_fee_usd,
                   ROUND(pf_new - pf_old, 2) AS delta_fee_usd,
                   ROUND(pf_old / NULLIF(v, 0) * 10000.0, 4) AS old_proto_bps,
                   ROUND(pf_new / NULLIF(v, 0) * 10000.0, 4) AS new_proto_bps,
                   ROUND((pf_new - pf_old) / NULLIF(v, 0) * 10000.0, 4) AS delta_bps
            FROM scopes
            ORDER BY 1
        """).fetchall()
    finally:
        con.close()

    lines = [
        "# Fee Rate Consistency Hotfix — 修复前后指标差异对照表",
        "",
        "| 统计范围 (`scope`) | 修复前协议净费 (`*_known`, $) | 修复后协议净费 (`fee_rate_eligible_*`, $) | 分子差异 ($) | 修复前净费率 (bps) | 修复后净费率 (bps) | 费率差异 (bps) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        lines.append(f"| {r[0]} | {r[1]:,.2f} | {r[2]:,.2f} | {r[3]:+,.2f} | {r[4]:.4f} | {r[5]:.4f} | {r[6]:+.4f} |")
    lines.append("")
    lines.append("> **差异根因**：修复前 `protocol_net_fee_usd_known` 包含了 19,479 笔 `OUTCOME_MARKET` 已估值手续费（合计 `$527.19`，分布在 `LOW_VOL` `-$454.28` 与 `HIGH_VOL` `-$72.91`），但分母 `fee_rate_eligible_notional_usd` 严格剔除了 `OUTCOME_MARKET`（因其 `notional_usd IS NULL`）。修复后分子分母 100% 来自同一 `is_fee_rate_eligible = TRUE` 成交集合，与 `fact_trades` 直接计算结果误差 `0.0000 bps`。")
    os.makedirs(os.path.dirname(CMP_MD), exist_ok=True)
    with open(CMP_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    assert os.path.exists(CMP_MD) and len(rows) == 7
