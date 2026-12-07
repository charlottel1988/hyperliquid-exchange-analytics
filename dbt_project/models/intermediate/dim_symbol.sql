WITH sym AS (
    SELECT * FROM {{ ref('stg_symbols') }}
),
observed_syms AS (
    SELECT DISTINCT
        symbol_key,
        display_symbol,
        market_type
    FROM {{ ref('fact_trades') }}
    UNION
    SELECT DISTINCT
        symbol_key,
        symbol_key AS display_symbol,
        'PERP' AS market_type
    FROM {{ ref('fact_funding') }}
),
missing_from_meta AS (
    SELECT
        o.symbol_key,
        o.display_symbol,
        o.market_type,
        CAST(NULL AS VARCHAR) AS base_token,
        CAST(NULL AS VARCHAR) AS quote_token,
        CAST(NULL AS INTEGER) AS sz_decimals,
        CAST(NULL AS INTEGER) AS max_leverage,
        CAST(NULL AS INTEGER) AS margin_table_id,
        TRUE AS is_delisted,
        CAST(NULL AS DOUBLE) AS snapshot_mark_px,
        CAST(NULL AS DOUBLE) AS snapshot_oracle_px,
        CAST(NULL AS DOUBLE) AS snapshot_funding_1h,
        CAST(NULL AS DOUBLE) AS snapshot_open_interest,
        CAST(NULL AS DOUBLE) AS snapshot_day_ntl_vlm_usd
    FROM observed_syms o
    LEFT JOIN sym s ON o.symbol_key = s.symbol_key
    WHERE s.symbol_key IS NULL
)
SELECT * FROM (
    SELECT * FROM sym
    UNION ALL
    SELECT * FROM missing_from_meta
) t
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY symbol_key
    ORDER BY CASE WHEN market_type = 'PERP' THEN 1 WHEN market_type = 'SPOT' THEN 2 ELSE 3 END
) = 1
