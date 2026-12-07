SELECT
    LOWER(TRIM(account_address)) AS account_address,
    TRIM(sampling_stratum) AS sampling_stratum,
    TRIM(account_source) AS account_source,
    sampling_rule,
    COALESCE(CAST(overlap_with_leaderboard AS BOOLEAN), FALSE) AS overlap_with_leaderboard,
    COALESCE(CAST(in_pilot_20 AS BOOLEAN), FALSE) AS in_pilot_20,
    CAST(snapshot_account_value_usd AS DOUBLE) AS snapshot_account_value_usd,
    CAST(snapshot_30d_vlm_usd AS DOUBLE) AS snapshot_30d_vlm_usd,
    CAST(snapshot_30d_pnl_usd AS DOUBLE) AS snapshot_30d_pnl_usd,
    CAST(snapshot_alltime_vlm_usd AS DOUBLE) AS snapshot_alltime_vlm_usd,
    CAST(snapshot_alltime_pnl_usd AS DOUBLE) AS snapshot_alltime_pnl_usd,
    sampling_time_utc,
    CAST(random_seed AS INTEGER) AS random_seed
FROM {{ source('raw_hyperliquid', 'raw_accounts') }}
QUALIFY ROW_NUMBER() OVER (PARTITION BY LOWER(TRIM(account_address)) ORDER BY sampling_time_utc) = 1
