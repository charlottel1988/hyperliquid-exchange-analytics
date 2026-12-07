WITH src AS (
    SELECT
        LOWER(TRIM(account_address)) AS account_address,
        CAST(time_ms AS BIGINT) AS time_ms,
        EPOCH_MS(CAST(time_ms AS BIGINT)) AS funding_ts_utc,
        CAST(EPOCH_MS(CAST(time_ms AS BIGINT)) AS DATE) AS funding_date_utc,
        COALESCE(tx_hash, '') AS tx_hash,
        TRIM(coin) AS symbol_key,
        CAST(usdc_amount AS DOUBLE) AS funding_cashflow_usd,
        CAST(szi AS DOUBLE) AS position_size_base,
        CAST(funding_rate AS DOUBLE) AS funding_rate_1h,
        CAST(n_samples AS INTEGER) AS n_samples
    FROM {{ source('raw_hyperliquid', 'raw_funding') }}
),
dedup AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY account_address, time_ms, symbol_key, tx_hash
            ORDER BY funding_cashflow_usd DESC
        ) AS _rn
    FROM src
)
SELECT
    MD5(account_address || '|' || CAST(time_ms AS VARCHAR) || '|' || COALESCE(symbol_key, '') || '|' || tx_hash) AS funding_pk,
    account_address,
    time_ms,
    funding_ts_utc,
    funding_date_utc,
    tx_hash,
    symbol_key,
    funding_cashflow_usd,
    CASE
        WHEN funding_cashflow_usd > 0 THEN 'RECEIVED'
        WHEN funding_cashflow_usd < 0 THEN 'PAID'
        ELSE 'ZERO'
    END AS funding_direction,
    position_size_base,
    funding_rate_1h,
    n_samples
FROM dedup
WHERE _rn = 1
