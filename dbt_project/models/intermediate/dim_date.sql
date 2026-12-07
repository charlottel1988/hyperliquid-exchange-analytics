WITH bounds AS (
    SELECT
        LEAST(
            COALESCE(MIN(requested_start_date), DATE '2026-06-01'),
            COALESCE((SELECT MIN(trade_date_utc) FROM {{ ref('fact_trades') }}), DATE '2026-06-01')
        ) AS min_dt,
        GREATEST(
            COALESCE(MAX(requested_end_date), CURRENT_DATE),
            COALESCE((SELECT MAX(trade_date_utc) FROM {{ ref('fact_trades') }}), CURRENT_DATE)
        ) AS max_dt
    FROM {{ ref('fact_account_data_coverage') }}
),
spine AS (
    SELECT
        CAST(gs AS DATE) AS date_day
    FROM bounds,
    GENERATE_SERIES(min_dt, max_dt, INTERVAL 1 DAY) AS t(gs)
),
btc_px AS (
    SELECT
        date_utc AS date_day,
        close_px AS btc_close_usd,
        LAG(close_px) OVER (ORDER BY date_utc) AS prev_btc_close_usd
    FROM {{ ref('stg_daily_prices') }}
    WHERE price_coin = 'BTC'
)
SELECT
    s.date_day,
    EXTRACT(YEAR FROM s.date_day) AS year_num,
    EXTRACT(MONTH FROM s.date_day) AS month_num,
    EXTRACT(DAY FROM s.date_day) AS day_of_month,
    DATE_TRUNC('week', s.date_day) AS week_start_date,
    DATE_TRUNC('month', s.date_day) AS month_start_date,
    EXTRACT(ISODOW FROM s.date_day) AS iso_day_of_week,
    (EXTRACT(ISODOW FROM s.date_day) IN (6, 7)) AS is_weekend,
    b.btc_close_usd,
    CASE
        WHEN b.prev_btc_close_usd > 0 THEN (b.btc_close_usd / b.prev_btc_close_usd) - 1.0
        ELSE NULL
    END AS btc_daily_return
FROM spine s
LEFT JOIN btc_px b ON s.date_day = b.date_day
ORDER BY s.date_day
