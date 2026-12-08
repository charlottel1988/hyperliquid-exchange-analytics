"""
Phase 4 Final Freeze 统一指标计算工具库 (`src/analysis/metrics_utils.py`)

确保专项分析报告 (`analyze_trading_performance.py`) 与自动化月报 (`generate_business_reports.py`)
使用完全一致的：
  1. 零残差三因子 LMDI 拆解函数 `lmdi_3factor()`
  2. 有效成交笔数与月度固定完整样本聚合口径（严格限定 `is_full_calendar_day = TRUE` 且 `notional_usd IS NOT NULL`）
"""
from __future__ import annotations

import math

import duckdb
import numpy as np
import pandas as pd


def lmdi_3factor(
    v0: float,
    v1: float,
    a0: float,
    a1: float,
    tpa0: float,
    tpa1: float,
    ats0: float,
    ats1: float,
) -> tuple[float, float, float]:
    """对数均值迪氏指数 (LMDI) 三因子精确拆解：ΔV = ΔV_acc + ΔV_tpa + ΔV_ats（对账误差 $0.00）。"""
    if min(v0, v1, a0, a1, tpa0, tpa1, ats0, ats1) <= 0:
        return (np.nan, np.nan, np.nan)
    if abs(v1 - v0) < 1e-9:
        L = 0.5 * (v0 + v1)
    else:
        L = (v1 - v0) / (math.log(v1) - math.log(v0))
    return (
        L * math.log(a1 / a0),
        L * math.log(tpa1 / tpa0),
        L * math.log(ats1 / ats0),
    )


CANONICAL_MONTHLY_SQL = """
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
"""


def fetch_monthly_canonical(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(CANONICAL_MONTHLY_SQL).df()
