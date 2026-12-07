-- DWS 账户生命周期表（Phase 2 验收修复：API_FAILED 保持 NULL，纳入账户级观察截止日）
WITH cov AS (
    SELECT * FROM {{ ref('fact_account_data_coverage') }}
),
tr_stats AS (
    SELECT
        account_address,
        MIN(trade_date_utc) AS first_observed_trade_date,
        MAX(trade_date_utc) AS last_observed_trade_date,
        COUNT(DISTINCT trade_date_utc) AS active_trading_days,
        COUNT(DISTINCT DATE_TRUNC('week', trade_date_utc)) AS active_trading_weeks,
        COUNT(DISTINCT DATE_TRUNC('month', trade_date_utc)) AS active_trading_months,
        COUNT(*) AS total_trades,
        SUM(notional_usd) AS total_notional_usd,
        SUM(fee_usd) AS total_fee_usd_known,
        SUM(protocol_net_fee_usd) AS total_protocol_net_fee_usd_known
    FROM {{ ref('fact_trades') }}
    GROUP BY 1
)
SELECT
    c.account_address,
    c.sampling_stratum,
    c.account_source,
    c.coverage_status,
    c.fills_api_status,
    c.is_fill_truncated,
    c.eligible_long_window_analysis,
    c.eligible_short_window_7d,
    c.requested_start_date,
    c.requested_end_date,
    -- 严格命名：first_observed_trade_date 绝不等同于平台注册时间
    t.first_observed_trade_date,
    t.last_observed_trade_date,
    DATE_TRUNC('week', t.first_observed_trade_date) AS first_observed_cohort_week,
    DATE_TRUNC('month', t.first_observed_trade_date) AS first_observed_cohort_month,
    CASE
        WHEN t.first_observed_trade_date IS NOT NULL
        THEN DATE_DIFF('day', t.first_observed_trade_date, t.last_observed_trade_date)
        ELSE NULL
    END AS observed_lifespan_days,
    CASE
        WHEN t.last_observed_trade_date IS NOT NULL
        THEN DATE_DIFF('day', t.last_observed_trade_date, c.requested_end_date)
        ELSE NULL
    END AS recency_days_from_window_end,
    -- 数据不可用（API_FAILED）保持 NULL，严禁填 0
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.active_trading_days, 0) END AS active_trading_days,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.active_trading_weeks, 0) END AS active_trading_weeks,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.active_trading_months, 0) END AS active_trading_months,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.total_trades, 0) END AS total_trades,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE COALESCE(t.total_notional_usd, 0.0) END AS total_notional_usd,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE t.total_fee_usd_known END AS total_fee_usd_known,
    CASE WHEN c.fills_api_status = 'API_FAILED' THEN NULL ELSE t.total_protocol_net_fee_usd_known END AS total_protocol_net_fee_usd_known,
    CASE
        WHEN c.fills_api_status = 'API_FAILED' THEN 'API_FAILED'
        WHEN c.fills_api_status = 'PARTIAL_SUCCESS' THEN 'PARTIAL_SUCCESS_FILLS'
        WHEN c.is_fill_truncated THEN 'HIGH_FREQ_TRUNCATED'
        WHEN t.total_trades IS NULL OR t.total_trades = 0 THEN 'NO_TRADES_IN_180D'
        WHEN DATE_DIFF('day', t.last_observed_trade_date, c.requested_end_date) <= 7 THEN 'ACTIVE_7D'
        WHEN DATE_DIFF('day', t.last_observed_trade_date, c.requested_end_date) <= 30 THEN 'ACTIVE_30D'
        WHEN DATE_DIFF('day', t.last_observed_trade_date, c.requested_end_date) <= 60 THEN 'COOLING_31_60D'
        ELSE 'DORMANT_60D_PLUS'
    END AS lifecycle_stage
FROM cov c
LEFT JOIN tr_stats t ON c.account_address = t.account_address
