SELECT
    UPPER(TRIM(price_coin)) AS price_coin,
    CAST(date_utc AS DATE) AS date_utc,
    CAST(open_px AS DOUBLE) AS open_px,
    CAST(close_px AS DOUBLE) AS close_px,
    CAST(high_px AS DOUBLE) AS high_px,
    CAST(low_px AS DOUBLE) AS low_px,
    CAST(volume_base AS DOUBLE) AS volume_base,
    CAST(n_trades AS BIGINT) AS n_trades
FROM {{ source('raw_hyperliquid', 'raw_daily_prices') }}
QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(price_coin)), CAST(date_utc AS DATE) ORDER BY n_trades DESC) = 1
