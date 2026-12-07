"""
Phase 2 / Phase 3 核心工程、接口独立恢复、增量幂等与金融核算不变量单元测试
(`exchange-business-analytics/tests/test_phase2_invariants.py`)
"""
from __future__ import annotations

import gzip
import json
import os
import sys

import duckdb

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from src.ingest import collect_hyperliquid as ch
from src.ingest.export_from_archive import classify_endpoint_status


def test_six_state_endpoint_classification():
    assert classify_endpoint_status({"api_status": "OK", "unique_rows": 500, "hit_cap": False, "no_progress_stop": False}) == "COMPLETE_SUCCESS"
    assert classify_endpoint_status({"api_status": "OK", "unique_rows": 0, "hit_cap": False, "no_progress_stop": False}) == "NO_ACTIVITY"
    assert classify_endpoint_status({"api_status": "API_FAILED", "unique_rows": 0}) == "API_FAILED"
    assert classify_endpoint_status({"api_status": "API_FAILED", "unique_rows": 2000}) == "PARTIAL_SUCCESS"
    assert classify_endpoint_status({"api_status": "OK", "unique_rows": 3000, "no_progress_stop": True}) == "NO_PROGRESS_STOP"
    assert classify_endpoint_status({"api_status": "OK", "unique_rows": 10000, "hit_cap": True}, is_truncated=True) == "HARD_CAP_TRUNCATED"


def test_independent_endpoint_failure_recovery(tmp_path, monkeypatch):
    """验证缓存存在且仅 funding 接口失败时，只重拉 funding，绝不重拉健康的 fills 与 ledger。"""
    monkeypatch.setattr(ch, "RAW_ACC_DIR", str(tmp_path))
    addr = "0xtest_recovery_addr"
    arch_path = tmp_path / f"{addr}.json.gz"
    seed_bundle = {
        "account_address": addr,
        "requested_start_ms": 1000,
        "requested_end_ms": 5000,
        "collected_at_utc": "2026-12-03 00:00:00 UTC",
        "is_fill_truncated": False,
        "fills_meta": {"api_status": "OK", "pages_fetched": 1, "raw_rows": 1, "unique_rows": 1, "dup_rows": 0, "hit_cap": False, "no_progress_stop": False, "eff_start_ms": 2000, "eff_end_ms": 2000},
        "funding_meta": {"api_status": "API_FAILED", "pages_fetched": 1, "raw_rows": 0, "unique_rows": 0, "dup_rows": 0, "hit_cap": False, "no_progress_stop": False, "eff_start_ms": None, "eff_end_ms": None},
        "ledger_meta": {"api_status": "NO_ACTIVITY", "pages_fetched": 1, "raw_rows": 0, "unique_rows": 0, "dup_rows": 0, "hit_cap": False, "no_progress_stop": False, "eff_start_ms": None, "eff_end_ms": None},
        "fills": [{"tid": 1, "oid": 1, "time": 2000, "coin": "BTC"}],
        "funding": [],
        "ledger": [],
    }
    with gzip.open(arch_path, "wt", encoding="utf-8") as f:
        json.dump(seed_bundle, f)

    called_types = []

    class _StubClient:
        def post_info(self, payload, base_weight=20, max_retries=5):
            called_types.append(payload["type"])
            if payload["type"] == "userFunding":
                return [{"time": 3000, "hash": "0xh1", "delta": {"coin": "BTC", "usdc": "-1.25"}}]
            return []

    out = ch.collect_account(_StubClient(), addr, 1000, 5000, incremental=False)
    assert called_types == ["userFunding"], f"Expected only userFunding retry, got {called_types}"
    assert out["fills_meta"]["unique_rows"] == 1
    assert out["funding_meta"]["api_status"] == "OK"
    assert out["funding_meta"]["unique_rows"] == 1


def test_fixed_window_incremental_watermark_idempotency(tmp_path, monkeypatch):
    """验证固定时间窗口 + 接口级 watermark 增量更新重复执行 2 次的严格幂等性（零重复主键）。"""
    monkeypatch.setattr(ch, "RAW_ACC_DIR", str(tmp_path))
    addr = "0xtest_idempotent_addr"
    arch_path = tmp_path / f"{addr}.json.gz"
    seed_bundle = {
        "account_address": addr,
        "requested_start_ms": 1000,
        "requested_end_ms": 5000,
        "collected_at_utc": "2026-12-03 00:00:00 UTC",
        "is_fill_truncated": False,
        "fills_meta": {"api_status": "OK", "pages_fetched": 1, "raw_rows": 1, "unique_rows": 1, "dup_rows": 0, "hit_cap": False, "no_progress_stop": False, "eff_start_ms": 2000, "eff_end_ms": 2000},
        "funding_meta": {"api_status": "OK", "pages_fetched": 1, "raw_rows": 1, "unique_rows": 1, "dup_rows": 0, "hit_cap": False, "no_progress_stop": False, "eff_start_ms": 2000, "eff_end_ms": 2000},
        "ledger_meta": {"api_status": "NO_ACTIVITY", "pages_fetched": 1, "raw_rows": 0, "unique_rows": 0, "dup_rows": 0, "hit_cap": False, "no_progress_stop": False, "eff_start_ms": None, "eff_end_ms": None},
        "fills": [{"tid": 101, "oid": 1, "time": 2000, "coin": "ETH"}],
        "funding": [{"time": 2000, "hash": "0xf1", "delta": {"coin": "ETH", "usdc": "0.5"}}],
        "ledger": [],
    }
    with gzip.open(arch_path, "wt", encoding="utf-8") as f:
        json.dump(seed_bundle, f)

    class _IncClient:
        def post_info(self, payload, base_weight=20, max_retries=5):
            if payload["type"] == "userFillsByTime":
                # 返回含边界重复 tid=101 与新记录 tid=102
                return [
                    {"tid": 101, "oid": 1, "time": 2000, "coin": "ETH"},
                    {"tid": 102, "oid": 2, "time": 4000, "coin": "ETH"},
                ]
            if payload["type"] == "userFunding":
                return [
                    {"time": 2000, "hash": "0xf1", "delta": {"coin": "ETH", "usdc": "0.5"}},
                    {"time": 4000, "hash": "0xf2", "delta": {"coin": "ETH", "usdc": "-0.3"}},
                ]
            return []

    run1 = ch.collect_account(_IncClient(), addr, 1000, 6000, incremental=True)
    run2 = ch.collect_account(_IncClient(), addr, 1000, 6000, incremental=True)
    assert run1["fills_meta"]["unique_rows"] == 2
    assert run2["fills_meta"]["unique_rows"] == 2
    assert [x["tid"] for x in run2["fills"]] == [101, 102]
    assert run2["funding_meta"]["unique_rows"] == 2


def test_real_warehouse_reconciliation_and_null_invariants():
    db = os.path.join(os.path.dirname(__file__), "..", "data", "analytics.duckdb")
    con = duckdb.connect(db, read_only=True)
    try:
        # 1) 150 (COMPLETE/TRUNC) + 1 (PARTIAL_SUCCESS) = 151 distinct trade accounts
        n_trade_acc = con.execute("SELECT COUNT(DISTINCT account_address) FROM main_intermediate.fact_trades").fetchone()[0]
        n_cov_with_fills = con.execute("SELECT COUNT(*) FROM main_intermediate.fact_account_data_coverage WHERE fills_unique_rows > 0").fetchone()[0]
        assert n_trade_acc == n_cov_with_fills == 151

        # 2) API_FAILED accounts MUST have NULL behavior metrics in dim_account
        zero_filled = con.execute("""
            SELECT COUNT(*) FROM main_intermediate.dim_account
            WHERE fills_api_status = 'API_FAILED' AND total_observed_trades IS NOT NULL
        """).fetchone()[0]
        assert zero_filled == 0

        # 3) Unverified quote markets (OUTCOME_MARKET / OTHER) MUST keep notional_usd NULL
        bad_notional = con.execute("""
            SELECT COUNT(*) FROM main_intermediate.fact_trades
            WHERE notional_valuation_status IN ('UNVERIFIED_OUTCOME_MARKET_QUOTE', 'UNVERIFIED_QUOTE_TOKEN')
              AND notional_usd IS NOT NULL
        """).fetchone()[0]
        assert bad_notional == 0

        # 4) Protocol net fee == fee_usd - builder_fee_usd for every valued trade
        fee_diff = con.execute("""
            SELECT MAX(ABS(protocol_net_fee_usd - (fee_usd - builder_fee_usd)))
            FROM main_intermediate.fact_trades
            WHERE fee_usd IS NOT NULL
        """).fetchone()[0]
        assert fee_diff < 1e-9

        # 5) Truncated / partial / API_FAILED accounts MUST NOT be classified as DORMANT_OVER_30D
        mis_dormant = con.execute("""
            SELECT COUNT(*) FROM main_marts.ads_account_segmentation
            WHERE (current_is_fill_truncated OR current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS'))
              AND pit_behavior_segment = 'DORMANT_OVER_30D'
        """).fetchone()[0]
        assert mis_dormant == 0
    finally:
        con.close()


def test_phase4_calibrated_marts_schema_and_invariants():
    """验证 Phase 4 最终口径修正字段与不变量（30d RFM 闭区间、coverage-sensitive 分类、自然日基线）。"""
    db = os.path.join(os.path.dirname(__file__), "..", "data", "analytics.duckdb")
    con = duckdb.connect(db, read_only=True)
    try:
        # 1) RFM 30 天闭区间 [rfm_window_start_date, rfm_window_end_date] 严格相差 29 天（共 30 个自然日）
        bad_span = con.execute("""
            SELECT COUNT(*) FROM main_marts.ads_account_segmentation
            WHERE DATE_DIFF('day', rfm_window_start_date, rfm_window_end_date) <> 29
        """).fetchone()[0]
        assert bad_span == 0

        # 2) coverage-sensitive anomalies 显式标记为 11 天
        n_cov_sens = con.execute("""
            SELECT COUNT(*) FROM main_marts.ads_anomaly_monitoring
            WHERE is_coverage_sensitive_anomaly = TRUE
              AND anomaly_panel_classification = 'COVERAGE_SENSITIVE_ANOMALY'
        """).fetchone()[0]
        assert n_cov_sens == 11
    finally:
        con.close()


def test_phase4_automated_reports_exist_and_clean():
    """验证自动化生成的 Daily / Weekly / Monthly 经营报告真实存在且不含占位符或 NaN。"""
    base = os.path.join(os.path.dirname(__file__), "..", "reports", "automated")
    expected = [
        "daily_trading_report_2026-11-14.md",
        "weekly_business_review_2026-11-23.md",
        "monthly_performance_review_2026-11.md",
    ]
    for fname in expected:
        p = os.path.join(base, fname)
        assert os.path.exists(p), f"Missing automated report: {p}"
        txt = open(p, encoding="utf-8").read()
        assert len(txt) > 500
        assert "[TBD]" not in txt and "nan%" not in txt.lower()


def test_metabase_sql_queries_execute_cleanly():
    """逐条执行 bi/metabase_queries.sql 中全部 20 条看板 SQL，验证零字段缺失、零语法错误且返回非空结果。"""
    sql_path = os.path.join(os.path.dirname(__file__), "..", "bi", "metabase_queries.sql")
    raw = open(sql_path, encoding="utf-8").read()
    # 按分号拆分有效 SELECT 语句，并将 PostgreSQL schema `marts.` 映射为 DuckDB `main_marts.`
    stmts = []
    for chunk in raw.split(";"):
        lines = [ln for ln in chunk.splitlines() if not ln.strip().startswith("--")]
        body = "\n".join(lines).strip()
        if body:
            stmts.append(body.replace("marts.", "main_marts."))
    assert len(stmts) == 20, f"Expected 20 Metabase SQL queries, found {len(stmts)}"

    db = os.path.join(os.path.dirname(__file__), "..", "data", "analytics.duckdb")
    con = duckdb.connect(db, read_only=True)
    try:
        for idx, stmt in enumerate(stmts, 1):
            rows = con.execute(stmt).fetchall()
            assert len(rows) > 0, f"Metabase query #{idx} returned 0 rows"
    finally:
        con.close()


def test_lmdi_report_and_monthly_mpr_exact_parity():
    """验证交易经营专项报告与自动化月报 2026-10 -> 2026-11 的 LMDI 三因子数值精确到分一致。"""
    base = os.path.join(os.path.dirname(__file__), "..", "reports")
    tr_txt = open(os.path.join(base, "TRADING_PERFORMANCE_REPORT.md"), encoding="utf-8").read()
    mpr_txt = open(os.path.join(base, "automated", "monthly_performance_review_2026-11.md"), encoding="utf-8").read()
    for token in ("150,706,653.51", "57,346,721.69", "74,435,434.29", "18,924,497.53"):
        assert token in tr_txt, f"Missing {token} in TRADING_PERFORMANCE_REPORT.md"
        assert token in mpr_txt, f"Missing {token} in monthly_performance_review_2026-11.md"

