-- 业务核对测试 1：fact_trades 总名义成交额必须与 dws_symbol_daily 及 ads_trading_overview 精确一致（误差 < $0.01）
WITH f AS (
    SELECT COALESCE(SUM(notional_usd), 0.0) AS f_notional FROM {{ ref('fact_trades') }}
),
s AS (
    SELECT COALESCE(SUM(notional_usd), 0.0) AS s_notional FROM {{ ref('dws_symbol_daily') }}
),
a AS (
    SELECT COALESCE(SUM(notional_usd), 0.0) AS a_notional FROM {{ ref('ads_trading_overview') }}
)
SELECT f.f_notional, s.s_notional, a.a_notional
FROM f CROSS JOIN s CROSS JOIN a
WHERE ABS(f.f_notional - s.s_notional) > 0.01
   OR ABS(f.f_notional - a.a_notional) > 0.01
