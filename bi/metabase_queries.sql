-- ============================================================================
-- Hyperliquid Exchange Business Analytics — 5 Metabase Dashboards Verified SQL
-- All column names verified against PostgreSQL 16 `marts.*` & DuckDB `main_marts.*`.
-- Effective fee rates strictly use SUM(fee) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000
-- (NEVER AVG of daily rates).
-- Metabase optional Field Filters: [[AND {{date_range}}]], [[AND {{market_type}}]], [[AND {{sampling_stratum}}]]
-- ============================================================================

-- [D1-Q1] Executive Overview: Total Verified Notional ($M) — All vs Complete Panel
SELECT 'All Observed' AS scope,
       ROUND(CAST(SUM(notional_usd) AS NUMERIC) / 1e6, 2) AS notional_m,
       ROUND(CAST(SUM(protocol_net_fee_usd_known) AS NUMERIC), 2) AS protocol_net_fee_usd
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true
UNION ALL
SELECT 'Fixed Complete Panel' AS scope,
       ROUND(CAST(SUM(complete_panel_notional_usd) AS NUMERIC) / 1e6, 2) AS notional_m,
       ROUND(CAST(SUM(complete_panel_protocol_net_fee_usd) AS NUMERIC), 2) AS protocol_net_fee_usd
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true;

-- [D1-Q2] Executive Overview: Daily Notional Volume ($M) — All vs Complete Panel
SELECT date_day,
       ROUND(CAST(notional_usd AS NUMERIC) / 1e6, 2) AS all_observed_m,
       ROUND(CAST(complete_panel_notional_usd AS NUMERIC) / 1e6, 2) AS complete_panel_m
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true
ORDER BY date_day;

-- [D1-Q3] Executive Overview: Daily Protocol Net Fee ($) & Aligned Effective Take Rate (bps)
SELECT date_day,
       ROUND(CAST(protocol_net_fee_usd_known AS NUMERIC), 2) AS protocol_net_fee_usd,
       ROUND(CAST(effective_protocol_net_fee_bps AS NUMERIC), 3) AS eff_net_bps
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true
ORDER BY date_day;

-- [D1-Q4] Executive Overview: Active Trading Accounts & External Net Transfer Flow ($M)
SELECT date_day,
       active_trading_accounts,
       complete_panel_active_accounts,
       ROUND(CAST(external_net_flow_usd AS NUMERIC) / 1e6, 2) AS external_net_flow_m
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true
ORDER BY date_day;

-- [D2-Q1] Trading Performance: Monthly Volume Comparison ($M) — All vs Complete Panel (Full Months >=28d)
SELECT CAST(DATE_TRUNC('month', date_day) AS DATE) AS month_start,
       COUNT(*) AS full_days,
       ROUND(CAST(SUM(notional_usd) AS NUMERIC) / 1e6, 2) AS all_notional_m,
       ROUND(CAST(SUM(complete_panel_notional_usd) AS NUMERIC) / 1e6, 2) AS cp_notional_m
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true
GROUP BY 1
HAVING COUNT(*) >= 28
ORDER BY 1;

-- [D2-Q2] Trading Performance: Market Mix Volume ($M) & Fee-Rate-Eligible Trades
SELECT market_type,
       ROUND(CAST(SUM(fee_rate_eligible_notional_usd) AS NUMERIC) / 1e6, 2) AS eligible_notional_m,
       SUM(fee_rate_eligible_trades) AS eligible_trades
FROM marts.ads_fee_analysis
GROUP BY 1
ORDER BY 2 DESC;

-- [D2-Q3] Trading Performance: Daily Maker vs Taker Volume ($M)
SELECT date_day,
       ROUND(CAST(taker_notional_usd AS NUMERIC) / 1e6, 2) AS taker_m,
       ROUND(CAST(maker_notional_usd AS NUMERIC) / 1e6, 2) AS maker_m
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true
ORDER BY date_day;

-- [D2-Q4] Trading Performance: Monthly Complete Panel Activity & Avg Trade Size ($)
SELECT CAST(DATE_TRUNC('month', date_day) AS DATE) AS month_start,
       COUNT(*) AS full_days,
       ROUND(CAST(AVG(complete_panel_active_accounts) AS NUMERIC), 1) AS avg_cp_dau,
       SUM(complete_panel_trade_count) AS cp_trades,
       ROUND(CAST(SUM(complete_panel_notional_usd) / NULLIF(SUM(complete_panel_trade_count), 0) AS NUMERIC), 2) AS cp_avg_trade_usd
FROM marts.ads_trading_overview
WHERE is_full_calendar_day = true
GROUP BY 1
HAVING COUNT(*) >= 28
ORDER BY 1;

-- [D3-Q1] Retention & Segmentation: Weighted Weekly Cohort Retention Curve (W0-W12)
SELECT week_offset,
       SUM(eligible_cohort_size) AS eligible_denom,
       SUM(retained_accounts) AS retained,
       ROUND(100.0 * CAST(SUM(retained_accounts) AS NUMERIC) / NULLIF(SUM(eligible_cohort_size), 0), 2) AS retention_pct
FROM marts.ads_account_retention
WHERE week_offset BETWEEN 0 AND 12
  AND eligible_cohort_size > 0
GROUP BY 1
ORDER BY 1;

-- [D3-Q2] Retention & Segmentation: Weekly Cohort Retention Matrix (First Observed Trade Week)
SELECT cohort_week,
       MAX(eligible_cohort_size) FILTER (WHERE week_offset = 0) AS w0_size,
       ROUND(100.0 * CAST(MAX(retention_rate) FILTER (WHERE week_offset = 1) AS NUMERIC), 1) AS w1_pct,
       ROUND(100.0 * CAST(MAX(retention_rate) FILTER (WHERE week_offset = 4) AS NUMERIC), 1) AS w4_pct,
       ROUND(100.0 * CAST(MAX(retention_rate) FILTER (WHERE week_offset = 8) AS NUMERIC), 1) AS w8_pct
FROM marts.ads_account_retention
WHERE is_fully_right_censored = false
GROUP BY 1
HAVING MAX(eligible_cohort_size) FILTER (WHERE week_offset = 0) >= 2
ORDER BY 1;

-- [D3-Q3] Retention & Segmentation: PIT 30d RFM Value Contribution (2026-11-30, Complete Pool N=125)
SELECT pit_behavior_segment,
       COUNT(*) AS accounts,
       ROUND(CAST(SUM(pit_notional_30d_usd) AS NUMERIC) / 1e6, 2) AS notional_30d_m,
       ROUND(CAST(SUM(pit_protocol_net_fee_30d_usd) AS NUMERIC), 2) AS proto_net_fee_30d
FROM marts.ads_account_segmentation
WHERE as_of_date = DATE '2026-11-30'
  AND has_full_30d_obs_window = true
  AND current_eligible_long_window = true
GROUP BY 1
ORDER BY 3 DESC;

-- [D3-Q4] Retention & Segmentation: Monthly PIT Segment Composition (Complete Pool)
SELECT as_of_date,
       pit_behavior_segment,
       COUNT(*) AS accounts
FROM marts.ads_account_segmentation
WHERE has_full_30d_obs_window = true
  AND current_eligible_long_window = true
GROUP BY 1, 2
ORDER BY 1, 2;

-- [D4-Q1] Fee & Monetization: Fee Breakdown & Strictly Aligned Effective Rate (bps) by Market Type
SELECT market_type,
       ROUND(CAST(SUM(fee_rate_eligible_notional_usd) AS NUMERIC), 2) AS eligible_notional_usd,
       ROUND(CAST(SUM(fee_rate_eligible_total_fee_usd) AS NUMERIC), 2) AS eligible_user_fee_usd,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) AS NUMERIC), 2) AS eligible_protocol_net_fee_usd,
       ROUND(CAST(SUM(builder_fee_usd) AS NUMERIC), 2) AS builder_fee_usd,
       ROUND(CAST(SUM(maker_rebate_usd) AS NUMERIC), 2) AS maker_rebate_usd,
       ROUND(CAST(SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_user_bps,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_proto_net_bps
FROM marts.ads_fee_analysis
GROUP BY 1
ORDER BY 4 DESC;

-- [D4-Q2] Fee & Monetization: HIP-3 Exclusion Sensitivity (Strictly Aligned Ratio-of-Sums bps)
SELECT 'All Fee-Rate-Eligible (Incl. PERP_HIP3)' AS scope,
       ROUND(CAST(SUM(fee_rate_eligible_notional_usd) AS NUMERIC) / 1e6, 2) AS notional_m,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) AS NUMERIC), 2) AS eligible_proto_net_fee_usd,
       ROUND(CAST(SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_user_bps,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_proto_bps
FROM marts.ads_fee_analysis
UNION ALL
SELECT 'Strict Verified-Quote Only (Excl. PERP_HIP3)' AS scope,
       ROUND(CAST(SUM(fee_rate_eligible_notional_usd) AS NUMERIC) / 1e6, 2) AS notional_m,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) AS NUMERIC), 2) AS eligible_proto_net_fee_usd,
       ROUND(CAST(SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_user_bps,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_proto_bps
FROM marts.ads_fee_analysis
WHERE market_type <> 'PERP_HIP3';

-- [D4-Q3] Fee & Monetization: Fee Contribution & Strictly Aligned Effective Rate by Sampling Stratum
SELECT sampling_stratum,
       ROUND(CAST(SUM(fee_rate_eligible_notional_usd) AS NUMERIC) / 1e6, 2) AS notional_m,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) AS NUMERIC), 2) AS eligible_protocol_net_fee_usd,
       ROUND(CAST(SUM(builder_fee_usd) AS NUMERIC), 2) AS builder_fee_usd,
       ROUND(CAST(SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_user_bps,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_proto_bps
FROM marts.ads_fee_analysis
GROUP BY 1
ORDER BY 3 DESC;

-- [D4-Q4] Fee & Monetization: Monthly Protocol Net Fee vs Builder Fee & Strictly Aligned Net Rate Trend
SELECT CAST(DATE_TRUNC('month', date_day) AS DATE) AS month_start,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) AS NUMERIC), 2) AS eligible_protocol_net_fee_usd,
       ROUND(CAST(SUM(builder_fee_usd) AS NUMERIC), 2) AS builder_fee_usd,
       ROUND(CAST(SUM(fee_rate_eligible_total_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_user_bps,
       ROUND(CAST(SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_proto_bps
FROM marts.ads_fee_analysis
GROUP BY 1
ORDER BY 1;

-- [D5-Q1] Anomaly & Data Quality: Fixed Complete Panel 14-Calendar-Day Z-Score vs MAD
SELECT date_day,
       ROUND(CAST(cp_notional_zscore_14d AS NUMERIC), 2) AS cp_zscore_14d,
       ROUND(CAST(LEAST(GREATEST(cp_notional_mad_zscore_14d, -10), 15) AS NUMERIC), 2) AS cp_mad_z_14d
FROM marts.ads_anomaly_monitoring
ORDER BY date_day;

-- [D5-Q2] Anomaly & Data Quality: Anomaly Panel Classification Summary
SELECT anomaly_panel_classification,
       COUNT(*) AS days
FROM marts.ads_anomaly_monitoring
GROUP BY 1
ORDER BY 2 DESC;

-- [D5-Q3] Anomaly & Data Quality: Confirmed & Coverage-Sensitive Anomaly Dates Drilldown
SELECT date_day,
       anomaly_panel_classification,
       anomaly_type,
       ROUND(CAST(notional_usd AS NUMERIC) / 1e6, 2) AS all_vol_m,
       ROUND(CAST(complete_panel_notional_usd AS NUMERIC) / 1e6, 2) AS cp_vol_m,
       ROUND(CAST(cp_notional_zscore_14d AS NUMERIC), 2) AS cp_z_14d,
       top_delta_display_symbol,
       ROUND(CAST(top_delta_symbol_change_usd AS NUMERIC) / 1e6, 2) AS top_sym_delta_m
FROM marts.ads_anomaly_monitoring
WHERE anomaly_panel_classification <> 'NORMAL'
ORDER BY date_day DESC;

-- [D5-Q4] Anomaly & Data Quality: 6-State Account Coverage & Valuation Quality by Stratum
SELECT sampling_stratum,
       accounts_sampled,
       fills_complete_success,
       fills_hard_cap_truncated,
       fills_partial_success,
       fills_api_failed,
       fills_no_activity_180d,
       truncated_pct,
       notional_usd_valuation_coverage_pct,
       fee_usd_valuation_coverage_pct
FROM marts.ads_data_quality
ORDER BY accounts_sampled DESC;
