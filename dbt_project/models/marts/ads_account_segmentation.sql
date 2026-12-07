-- ADS Point-in-Time 账户价值与行为分层（Phase 4 口径修正：明确 30 天闭区间 [as_of_date-29d, as_of_date] 起止时间与首尾完整自然日完整性校验）
WITH max_dt AS (
    SELECT
        MAX(CAST(requested_end_date - INTERVAL 1 DAY AS DATE)) AS last_full_window_date,
        MAX(requested_end_date) AS window_end_date
    FROM {{ ref('fact_account_data_coverage') }}
),
as_of_dates AS (
    SELECT DISTINCT LAST_DAY(date_day) AS as_of_date
    FROM {{ ref('dim_date') }}
    WHERE LAST_DAY(date_day) <= (SELECT last_full_window_date FROM max_dt)
    UNION
    SELECT last_full_window_date AS as_of_date FROM max_dt
),
acc_spine AS (
    SELECT
        d.as_of_date,
        a.account_address,
        -- 严格 30 个完整自然日闭区间起止时间
        CAST(d.as_of_date - INTERVAL 29 DAY AS DATE) AS rfm_window_start_date,
        d.as_of_date AS rfm_window_end_date,
        CAST(c.requested_start_date + INTERVAL 1 DAY AS DATE) AS first_full_obs_date,
        CAST(c.requested_end_date - INTERVAL 1 DAY AS DATE) AS last_full_obs_date,
        -- 30 天观察窗口完整性判断：窗口起止 30 天必须全部落在完整观察自然日 [first_full_obs_date, last_full_obs_date] 内
        (
            CAST(d.as_of_date - INTERVAL 29 DAY AS DATE) >= CAST(c.requested_start_date + INTERVAL 1 DAY AS DATE)
            AND d.as_of_date <= CAST(c.requested_end_date - INTERVAL 1 DAY AS DATE)
        ) AS has_full_30d_obs_window,
        -- 明确前缀 current_*：采集时点元数据，严禁作为历史预测特征
        a.sampling_stratum AS current_sampling_stratum,
        a.account_source AS current_account_source,
        a.fills_api_status AS current_fills_api_status,
        a.is_fill_truncated AS current_is_fill_truncated,
        a.eligible_long_window_analysis AS current_eligible_long_window
    FROM as_of_dates d
    CROSS JOIN {{ ref('dim_account') }} a
    INNER JOIN {{ ref('fact_account_data_coverage') }} c ON a.account_address = c.account_address
),
pit_metrics AS (
    SELECT
        s.as_of_date,
        s.account_address,
        MAX(tr.date_day) AS pit_last_trade_date,
        MIN(tr.date_day) AS pit_first_observed_trade_date,
        COUNT(DISTINCT tr.date_day) FILTER (WHERE tr.date_day BETWEEN s.rfm_window_start_date AND s.rfm_window_end_date) AS pit_active_days_30d,
        SUM(tr.trade_count) FILTER (WHERE tr.date_day BETWEEN s.rfm_window_start_date AND s.rfm_window_end_date) AS pit_trades_30d,
        SUM(tr.notional_usd) FILTER (WHERE tr.date_day BETWEEN s.rfm_window_start_date AND s.rfm_window_end_date) AS pit_notional_30d_usd,
        SUM(tr.fee_usd_known) FILTER (WHERE tr.date_day BETWEEN s.rfm_window_start_date AND s.rfm_window_end_date) AS pit_user_fee_30d_usd,
        SUM(tr.protocol_net_fee_usd_known) FILTER (WHERE tr.date_day BETWEEN s.rfm_window_start_date AND s.rfm_window_end_date) AS pit_protocol_net_fee_30d_usd,
        SUM(tr.taker_notional_usd) FILTER (WHERE tr.date_day BETWEEN s.rfm_window_start_date AND s.rfm_window_end_date) AS pit_taker_notional_30d_usd,
        SUM(tr.notional_usd) AS pit_cum_notional_usd,
        SUM(tr.closed_pnl_usdc) AS pit_cum_closed_pnl_usdc
    FROM acc_spine s
    LEFT JOIN {{ ref('dws_account_daily') }} tr
      ON s.account_address = tr.account_address
     AND tr.trade_count > 0
     AND tr.date_day <= s.as_of_date
    GROUP BY 1, 2
),
scored AS (
    SELECT
        s.as_of_date,
        s.account_address,
        s.rfm_window_start_date,
        s.rfm_window_end_date,
        s.has_full_30d_obs_window,
        s.current_sampling_stratum,
        s.current_account_source,
        s.current_fills_api_status,
        s.current_is_fill_truncated,
        s.current_eligible_long_window,
        m.pit_first_observed_trade_date,
        m.pit_last_trade_date,
        CASE
            WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL
            WHEN m.pit_last_trade_date IS NOT NULL THEN DATE_DIFF('day', m.pit_last_trade_date, s.as_of_date)
            ELSE NULL
        END AS pit_recency_days,
        CASE WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL ELSE COALESCE(m.pit_active_days_30d, 0) END AS pit_active_days_30d,
        CASE WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL ELSE COALESCE(m.pit_trades_30d, 0) END AS pit_trades_30d,
        CASE WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL ELSE COALESCE(m.pit_notional_30d_usd, 0.0) END AS pit_notional_30d_usd,
        CASE WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL ELSE COALESCE(m.pit_user_fee_30d_usd, 0.0) END AS pit_user_fee_30d_usd,
        CASE WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL ELSE COALESCE(m.pit_protocol_net_fee_30d_usd, 0.0) END AS pit_protocol_net_fee_30d_usd,
        CASE
            WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL
            WHEN COALESCE(m.pit_notional_30d_usd, 0.0) > 0 THEN m.pit_taker_notional_30d_usd / m.pit_notional_30d_usd
            ELSE NULL
        END AS pit_taker_ratio_30d,
        CASE WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL ELSE COALESCE(m.pit_cum_notional_usd, 0.0) END AS pit_cum_notional_usd,
        CASE WHEN s.current_fills_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN NULL ELSE COALESCE(m.pit_cum_closed_pnl_usdc, 0.0) END AS pit_cum_closed_pnl_usdc
    FROM acc_spine s
    LEFT JOIN pit_metrics m
      ON s.as_of_date = m.as_of_date
     AND s.account_address = m.account_address
)
SELECT
    *,
    -- 严格防止将截断户、部分成功户、失败户或未满 30 天完整自然日观察窗账户错误归类为休眠账户
    CASE
        WHEN current_fills_api_status = 'API_FAILED' THEN 'DATA_UNAVAILABLE_API_FAILED'
        WHEN current_fills_api_status = 'PARTIAL_SUCCESS' THEN 'EXCLUDED_PARTIAL_FILLS'
        WHEN current_is_fill_truncated THEN 'EXCLUDED_TRUNCATED_10K'
        WHEN NOT has_full_30d_obs_window THEN 'INSUFFICIENT_30D_WINDOW'
        WHEN pit_last_trade_date IS NULL THEN 'NO_OBSERVED_TRADE_YET'
        WHEN pit_recency_days > 30 THEN 'DORMANT_OVER_30D'
        WHEN pit_notional_30d_usd >= 10000000 THEN 'VIP_WHALE_30D_10M_PLUS'
        WHEN COALESCE(pit_taker_ratio_30d, 1.0) <= 0.30 AND pit_notional_30d_usd >= 500000 THEN 'CORE_MAKER_LIQUIDITY'
        WHEN pit_active_days_30d >= 10 OR pit_notional_30d_usd >= 1000000 THEN 'CORE_ACTIVE_TRADER'
        WHEN pit_recency_days <= 14 THEN 'RETAIL_ACTIVE_TRADER'
        ELSE 'COOLING_OCCASIONAL'
    END AS pit_behavior_segment
FROM scored
ORDER BY as_of_date, account_address
