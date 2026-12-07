WITH perps AS (
    SELECT
        TRIM(symbol) AS symbol_key,
        TRIM(symbol) AS display_symbol,
        'PERP' AS market_type,
        TRIM(symbol) AS base_token,
        'USDC' AS quote_token,
        CAST(sz_decimals AS INTEGER) AS sz_decimals,
        CAST(max_leverage AS INTEGER) AS max_leverage,
        CAST(margin_table_id AS INTEGER) AS margin_table_id,
        COALESCE(CAST(is_delisted AS BOOLEAN), FALSE) AS is_delisted,
        CAST(snapshot_mark_px AS DOUBLE) AS snapshot_mark_px,
        CAST(snapshot_oracle_px AS DOUBLE) AS snapshot_oracle_px,
        CAST(snapshot_funding_1h AS DOUBLE) AS snapshot_funding_1h,
        CAST(snapshot_open_interest AS DOUBLE) AS snapshot_open_interest,
        CAST(snapshot_day_ntl_vlm_usd AS DOUBLE) AS snapshot_day_ntl_vlm_usd
    FROM {{ source('raw_hyperliquid', 'raw_symbols') }}
),
spots AS (
    SELECT
        TRIM(spot_coin_id) AS symbol_key,
        COALESCE(base_token || '/' || quote_token, TRIM(spot_coin_id)) AS display_symbol,
        'SPOT' AS market_type,
        base_token,
        quote_token,
        CAST(NULL AS INTEGER) AS sz_decimals,
        CAST(1 AS INTEGER) AS max_leverage,
        CAST(NULL AS INTEGER) AS margin_table_id,
        FALSE AS is_delisted,
        CAST(snapshot_mark_px AS DOUBLE) AS snapshot_mark_px,
        CAST(NULL AS DOUBLE) AS snapshot_oracle_px,
        CAST(0.0 AS DOUBLE) AS snapshot_funding_1h,
        CAST(0.0 AS DOUBLE) AS snapshot_open_interest,
        CAST(snapshot_day_ntl_vlm_usd AS DOUBLE) AS snapshot_day_ntl_vlm_usd
    FROM {{ source('raw_hyperliquid', 'raw_spot_tokens') }}
    WHERE spot_coin_id IS NOT NULL
),
unioned AS (
    SELECT * FROM perps
    UNION ALL
    SELECT * FROM spots
)
SELECT *
FROM unioned
QUALIFY ROW_NUMBER() OVER (PARTITION BY symbol_key ORDER BY CASE WHEN market_type = 'PERP' THEN 1 ELSE 2 END) = 1
