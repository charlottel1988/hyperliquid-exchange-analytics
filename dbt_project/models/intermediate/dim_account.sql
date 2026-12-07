-- 账户维度表（Phase 2 验收修复：数据不可用/API_FAILED 账户严禁将交易行为指标填为 0，必须保持 NULL）
WITH acc AS (
    SELECT * FROM {{ ref('stg_accounts') }}
),
cov AS (
    SELECT * FROM {{ ref('fact_account_data_coverage') }}
),
tr_agg AS (
    SELECT
        account_address,
        MIN(trade_ts_utc) AS first_observed_trade_ts_utc,
        MAX(trade_ts_utc) AS last_observed_trade_ts_utc,
        MIN(trade_date_utc) AS first_observed_trade_date,
        MAX(trade_date_utc) AS last_observed_trade_date,
        COUNT(*) AS total_observed_trades,
        COUNT(DISTINCT trade_date_utc) AS active_trading_days,
        COUNT(DISTINCT symbol_key) AS distinct_symbols_traded,
        SUM(notional_usd) AS total_observed_notional_usd,
        SUM(fee_usd) AS total_observed_fee_usd,
        SUM(protocol_net_fee_usd) AS total_observed_protocol_net_fee_usd,
        SUM(builder_fee_usd) AS total_observed_builder_fee_usd,
        SUM(closed_pnl_usdc) AS total_observed_closed_pnl_usdc,
        AVG(CASE WHEN is_taker THEN 1.0 ELSE 0.0 END) AS taker_trade_ratio
    FROM {{ ref('fact_trades') }}
    GROUP BY 1
)
SELECT
    a.account_address,
    a.sampling_stratum,
    a.account_source,
    a.sampling_rule,
    a.overlap_with_leaderboard,
    a.in_pilot_20,
    a.sampling_time_utc,
    a.random_seed,
    a.snapshot_account_value_usd,
    a.snapshot_30d_vlm_usd,
    a.snapshot_30d_pnl_usd,
    a.snapshot_alltime_vlm_usd,
    a.snapshot_alltime_pnl_usd,
    -- 覆盖率与截断资格属性（严禁混淆首次观察时间与注册时间）
    c.coverage_status,
    c.fills_api_status,
    c.funding_api_status,
    c.ledger_api_status,
    c.is_fill_truncated,
    c.eligible_long_window_analysis,
    c.eligible_short_window_7d,
    c.fills_eff_span_days,
    -- 窗口内观测到的真实交易画像：API_FAILED 账户严格保持 NULL，仅 NO_ACTIVITY 账户为 0
    t.first_observed_trade_ts_utc,
    t.last_observed_trade_ts_utc,
    t.first_observed_trade_date,
    t.last_observed_trade_date,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.total_observed_trades, 0) END AS total_observed_trades,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.active_trading_days, 0) END AS active_trading_days,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.distinct_symbols_traded, 0) END AS distinct_symbols_traded,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.total_observed_notional_usd, 0.0) END AS total_observed_notional_usd,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE t.total_observed_fee_usd END AS total_observed_fee_usd,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE t.total_observed_protocol_net_fee_usd END AS total_observed_protocol_net_fee_usd,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.total_observed_builder_fee_usd, 0.0) END AS total_observed_builder_fee_usd,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.total_observed_closed_pnl_usdc, 0.0) END AS total_observed_closed_pnl_usdc,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE t.taker_trade_ratio END AS taker_trade_ratio
FROM acc a
INNER JOIN cov c ON a.account_address = c.account_address
LEFT JOIN tr_agg t ON a.account_address = t.account_address
