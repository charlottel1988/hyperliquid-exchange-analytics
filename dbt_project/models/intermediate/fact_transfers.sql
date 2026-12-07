WITH tr AS (
    SELECT
        *,
        CASE
            WHEN raw_token IN ('USDC', 'USDT', 'USDH') THEN raw_token
            WHEN raw_token LIKE 'U%' AND LENGTH(raw_token) > 3 THEN SUBSTRING(raw_token, 2)
            ELSE raw_token
        END AS valuation_coin_key
    FROM {{ ref('stg_transfers') }}
),
prices AS (
    SELECT * FROM {{ ref('stg_daily_prices') }}
)
SELECT
    t.transfer_pk,
    t.account_address,
    t.time_ms,
    t.transfer_ts_utc,
    t.transfer_date_utc,
    t.tx_hash,
    t.ledger_type,
    t.transfer_category,
    t.is_external_flow,
    t.raw_amount,
    t.raw_token,
    t.transfer_fee_native,
    CASE
        WHEN t.raw_amount IS NULL THEN NULL
        WHEN t.raw_token IN ('USDC', 'USDT', 'USDH') THEN t.raw_amount
        WHEN px.close_px IS NOT NULL THEN t.raw_amount * px.close_px
        ELSE NULL
    END AS amount_usd,
    CASE
        WHEN t.raw_amount IS NULL THEN 'NO_AMOUNT_FIELD'
        WHEN t.raw_token IN ('USDC', 'USDT', 'USDH') THEN 'DIRECT_STABLECOIN'
        WHEN px.close_px IS NOT NULL THEN 'HISTORICAL_DAILY_CLOSE_PX'
        ELSE 'UNPRICED_MISSING_HISTORICAL_PX'
    END AS valuation_status,
    CASE
        WHEN t.ledger_type = 'deposit' AND t.raw_amount IS NOT NULL AND t.raw_token IN ('USDC', 'USDT', 'USDH') THEN ABS(t.raw_amount)
        WHEN t.ledger_type = 'withdraw' AND t.raw_amount IS NOT NULL AND t.raw_token IN ('USDC', 'USDT', 'USDH') THEN -ABS(t.raw_amount)
        ELSE 0.0
    END AS external_net_flow_usd,
    t.source_address,
    t.destination_address
FROM tr t
LEFT JOIN prices px
  ON t.valuation_coin_key = px.price_coin
 AND t.transfer_date_utc = px.date_utc
