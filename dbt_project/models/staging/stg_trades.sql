WITH src AS (
    SELECT
        LOWER(TRIM(account_address)) AS account_address,
        CAST(tid AS BIGINT) AS tid,
        CAST(oid AS BIGINT) AS oid,
        tx_hash,
        CAST(time_ms AS BIGINT) AS time_ms,
        EPOCH_MS(CAST(time_ms AS BIGINT)) AS trade_ts_utc,
        CAST(EPOCH_MS(CAST(time_ms AS BIGINT)) AS DATE) AS trade_date_utc,
        TRIM(coin) AS raw_coin,
        TRIM(side) AS side,
        TRIM(dir) AS trade_dir,
        CAST(px AS DOUBLE) AS price,
        CAST(sz AS DOUBLE) AS size_base,
        ABS(CAST(px AS DOUBLE) * CAST(sz AS DOUBLE)) AS raw_notional_quote,
        CAST(start_position AS DOUBLE) AS start_position,
        CAST(closed_pnl AS DOUBLE) AS closed_pnl_usdc,
        CAST(crossed AS BOOLEAN) AS is_taker,
        CASE
            WHEN crossed = TRUE THEN 'TAKER'
            WHEN crossed = FALSE THEN 'MAKER'
            ELSE 'UNKNOWN'
        END AS liquidity_role,
        CAST(fee AS DOUBLE) AS fee_native,
        UPPER(TRIM(fee_token)) AS fee_token,
        COALESCE(CAST(builder_fee AS DOUBLE), 0.0) AS builder_fee_native,
        COALESCE(CAST(has_builder_fee AS BOOLEAN), FALSE) AS has_builder_fee,
        twap_id
    FROM {{ source('raw_hyperliquid', 'raw_trades') }}
),
dedup AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY account_address, tid, oid, time_ms, raw_coin
            ORDER BY tx_hash NULLS LAST
        ) AS _rn
    FROM src
),
spot_map AS (
    SELECT
        spot_coin_id,
        base_token,
        quote_token,
        base_token || '/' || quote_token AS spot_pair_name
    FROM {{ source('raw_hyperliquid', 'raw_spot_tokens') }}
),
perp_set AS (
    SELECT DISTINCT symbol FROM {{ source('raw_hyperliquid', 'raw_symbols') }}
)
SELECT
    MD5(
        d.account_address || '|' ||
        COALESCE(CAST(d.tid AS VARCHAR), '') || '|' ||
        COALESCE(CAST(d.oid AS VARCHAR), '') || '|' ||
        CAST(d.time_ms AS VARCHAR) || '|' ||
        COALESCE(d.raw_coin, '')
    ) AS trade_pk,
    d.account_address,
    d.tid,
    d.oid,
    d.tx_hash,
    d.time_ms,
    d.trade_ts_utc,
    d.trade_date_utc,
    d.raw_coin AS symbol_key,
    COALESCE(sm.spot_pair_name, d.raw_coin) AS display_symbol,
    CASE
        WHEN sm.spot_coin_id IS NOT NULL OR d.raw_coin LIKE '@%' OR d.raw_coin LIKE '%/%' THEN 'SPOT'
        WHEN d.raw_coin LIKE '%:%' THEN 'PERP_HIP3'
        WHEN d.raw_coin LIKE '#%' THEN 'OUTCOME_MARKET'
        WHEN ps.symbol IS NOT NULL THEN 'PERP'
        ELSE 'OTHER'
    END AS market_type,
    -- 明确保留原始报价币种（PERP 固定 USDC；SPOT 取 spotMeta quote_token；HIP-3 取结算稳定币；OUTCOME/OTHER 未由 meta 确认者标 UNVERIFIED）
    CASE
        WHEN ps.symbol IS NOT NULL THEN 'USDC'
        WHEN sm.spot_coin_id IS NOT NULL THEN UPPER(TRIM(COALESCE(sm.quote_token, 'UNVERIFIED')))
        WHEN d.raw_coin LIKE '%:%' AND d.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN d.fee_token
        WHEN d.raw_coin LIKE '#%' AND d.fee_token = 'USDC' THEN 'UNVERIFIED_OUTCOME_USDC'
        ELSE 'UNVERIFIED'
    END AS raw_quote_token,
    d.side,
    d.trade_dir,
    d.price,
    d.size_base,
    d.raw_notional_quote,
    d.start_position,
    d.closed_pnl_usdc,
    d.is_taker,
    d.liquidity_role,
    d.fee_native,
    d.fee_token,
    d.builder_fee_native,
    d.has_builder_fee,
    (d.fee_native < 0) AS is_maker_rebate,
    d.twap_id
FROM dedup d
LEFT JOIN spot_map sm ON d.raw_coin = sm.spot_coin_id
LEFT JOIN perp_set ps ON d.raw_coin = ps.symbol
WHERE d._rn = 1
