-- 业务核对测试 3：fact_funding 资金费总额必须与 dws_account_daily 资金费总额精确一致
WITH f AS (
    SELECT COALESCE(SUM(funding_cashflow_usd), 0.0) AS f_fund FROM {{ ref('fact_funding') }}
),
d AS (
    SELECT COALESCE(SUM(net_funding_cashflow_usd), 0.0) AS d_fund FROM {{ ref('dws_account_daily') }}
)
SELECT f.f_fund, d.d_fund
FROM f CROSS JOIN d
WHERE ABS(f.f_fund - d.d_fund) > 0.01
