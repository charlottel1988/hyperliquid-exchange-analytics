-- ADS 数仓质量、三接口精细状态、截断比例、去重统计与双估值覆盖率集市
WITH cov AS (
    SELECT * FROM {{ ref('fact_account_data_coverage') }}
),
fee_cov AS (
    SELECT
        a.sampling_stratum,
        COUNT(*) AS total_trades,
        COUNT(*) FILTER (WHERE t.notional_usd IS NOT NULL) AS priced_notional_trades,
        COUNT(*) FILTER (WHERE t.fee_valuation_status = 'DIRECT_STABLECOIN') AS stablecoin_fee_trades,
        COUNT(*) FILTER (WHERE t.fee_valuation_status = 'EOD_DAILY_CLOSE_APPROX') AS eod_px_fee_trades,
        COUNT(*) FILTER (WHERE t.fee_valuation_status = 'UNPRICED_MISSING_HISTORICAL_PX') AS unpriced_fee_trades,
        COUNT(*) FILTER (WHERE t.is_maker_rebate) AS maker_rebate_trades,
        COUNT(*) FILTER (WHERE t.has_builder_fee) AS builder_fee_trades,
        SUM(COALESCE(t.notional_usd, 0.0)) AS total_notional_usd,
        SUM(COALESCE(t.fee_usd, 0.0)) AS user_total_fee_usd_known,
        SUM(COALESCE(t.protocol_net_fee_usd, 0.0)) AS protocol_net_fee_usd_known,
        SUM(t.builder_fee_usd) AS builder_fee_usd
    FROM {{ ref('fact_trades') }} t
    LEFT JOIN {{ ref('dim_account') }} a ON t.account_address = a.account_address
    GROUP BY 1
)
SELECT
    c.sampling_stratum,
    COUNT(*) AS accounts_sampled,
    COUNT(*) FILTER (WHERE c.fills_api_status = 'COMPLETE_SUCCESS') AS fills_complete_success,
    COUNT(*) FILTER (WHERE c.fills_api_status = 'HARD_CAP_TRUNCATED') AS fills_hard_cap_truncated,
    COUNT(*) FILTER (WHERE c.fills_api_status = 'PARTIAL_SUCCESS') AS fills_partial_success,
    COUNT(*) FILTER (WHERE c.fills_api_status = 'NO_ACTIVITY') AS fills_no_activity_180d,
    COUNT(*) FILTER (WHERE c.fills_api_status = 'API_FAILED') AS fills_api_failed,
    COUNT(*) FILTER (WHERE c.fills_unique_rows > 0) AS accounts_with_observed_trades,
    ROUND(100.0 * COUNT(*) FILTER (WHERE c.is_fill_truncated) / COUNT(*), 2) AS truncated_pct,
    COUNT(*) FILTER (WHERE c.eligible_long_window_analysis) AS eligible_long_window_accounts,
    COUNT(*) FILTER (WHERE c.eligible_short_window_7d) AS eligible_short_window_7d_accounts,
    SUM(c.fills_unique_rows) AS fills_unique_rows,
    SUM(c.fills_dup_rows) AS fills_dup_rows_caught,
    SUM(c.funding_unique_rows) AS funding_unique_rows,
    SUM(c.ledger_unique_rows) AS transfers_unique_rows,
    ROUND(AVG(c.fills_eff_span_days) FILTER (WHERE c.fills_unique_rows > 0), 2) AS avg_eff_span_days,
    CASE
        WHEN COALESCE(f.total_trades, 0) > 0
        THEN ROUND(100.0 * CAST(f.priced_notional_trades AS DOUBLE) / f.total_trades, 2)
        ELSE 100.0
    END AS notional_usd_valuation_coverage_pct,
    COALESCE(f.stablecoin_fee_trades, 0) AS stablecoin_fee_trades,
    COALESCE(f.eod_px_fee_trades, 0) AS eod_px_fee_trades,
    COALESCE(f.unpriced_fee_trades, 0) AS unpriced_fee_trades,
    CASE
        WHEN COALESCE(f.total_trades, 0) > 0
        THEN ROUND(100.0 * (1.0 - CAST(f.unpriced_fee_trades AS DOUBLE) / f.total_trades), 2)
        ELSE 100.0
    END AS fee_usd_valuation_coverage_pct,
    COALESCE(f.maker_rebate_trades, 0) AS maker_rebate_trades,
    COALESCE(f.builder_fee_trades, 0) AS builder_fee_trades,
    COALESCE(f.total_notional_usd, 0.0) AS total_notional_usd,
    COALESCE(f.user_total_fee_usd_known, 0.0) AS user_total_fee_usd_known,
    COALESCE(f.protocol_net_fee_usd_known, 0.0) AS protocol_net_fee_usd_known,
    COALESCE(f.builder_fee_usd, 0.0) AS builder_fee_usd
FROM cov c
LEFT JOIN fee_cov f ON c.sampling_stratum = f.sampling_stratum
GROUP BY
    c.sampling_stratum, f.total_trades, f.priced_notional_trades, f.stablecoin_fee_trades,
    f.eod_px_fee_trades, f.unpriced_fee_trades, f.maker_rebate_trades, f.builder_fee_trades,
    f.total_notional_usd, f.user_total_fee_usd_known, f.protocol_net_fee_usd_known, f.builder_fee_usd
ORDER BY c.sampling_stratum
