-- 业务核对测试 2：fact_trades 已估值美元手续费与 Builder Fee 必须与 dws_account_fee_daily 精确一致
WITH f AS (
    SELECT
        COALESCE(SUM(fee_usd), 0.0) AS f_fee,
        COALESCE(SUM(builder_fee_usd), 0.0) AS f_builder
    FROM {{ ref('fact_trades') }}
),
d AS (
    SELECT
        COALESCE(SUM(fee_usd_known), 0.0) AS d_fee,
        COALESCE(SUM(builder_fee_usd), 0.0) AS d_builder
    FROM {{ ref('dws_account_fee_daily') }}
)
SELECT f.f_fee, d.d_fee, f.f_builder, d.d_builder
FROM f CROSS JOIN d
WHERE ABS(f.f_fee - d.d_fee) > 0.01
   OR ABS(f.f_builder - d.d_builder) > 0.01
