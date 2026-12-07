SELECT
    f.funding_pk,
    f.account_address,
    f.time_ms,
    f.funding_ts_utc,
    f.funding_date_utc,
    f.tx_hash,
    f.symbol_key,
    f.funding_cashflow_usd,
    f.funding_direction,
    CASE WHEN f.funding_cashflow_usd > 0 THEN f.funding_cashflow_usd ELSE 0.0 END AS funding_received_usd,
    CASE WHEN f.funding_cashflow_usd < 0 THEN ABS(f.funding_cashflow_usd) ELSE 0.0 END AS funding_paid_usd,
    f.position_size_base,
    f.funding_rate_1h,
    f.n_samples
FROM {{ ref('stg_funding') }} f
