-- ADS 每日核心经营指标异动监控（Final Freeze：补齐无成交交易对的完整自然日序列以识别下降贡献 + 前 14 自然日基线 + coverage-sensitive 分类）
WITH daily AS (
    SELECT
        date_day,
        is_full_calendar_day,
        active_trading_accounts,
        complete_panel_active_accounts,
        trade_count,
        notional_usd,
        complete_panel_notional_usd,
        user_total_fee_usd_known,
        protocol_net_fee_usd_known,
        complete_panel_protocol_net_fee_usd,
        net_funding_cashflow_usd,
        btc_daily_return
    FROM {{ ref('ads_trading_overview') }}
    WHERE trade_count > 0
      AND is_full_calendar_day = TRUE
),
rolled AS (
    SELECT
        *,
        AVG(notional_usd) OVER w14 AS notional_ma14_prev,
        STDDEV_SAMP(notional_usd) OVER w14 AS notional_sd14_prev,
        MEDIAN(notional_usd) OVER w14 AS notional_med14_prev,
        AVG(complete_panel_notional_usd) OVER w14 AS cp_notional_ma14_prev,
        STDDEV_SAMP(complete_panel_notional_usd) OVER w14 AS cp_notional_sd14_prev,
        MEDIAN(complete_panel_notional_usd) OVER w14 AS cp_notional_med14_prev,
        AVG(protocol_net_fee_usd_known) OVER w14 AS fee_ma14_prev,
        STDDEV_SAMP(protocol_net_fee_usd_known) OVER w14 AS fee_sd14_prev,
        AVG(complete_panel_protocol_net_fee_usd) OVER w14 AS cp_fee_ma14_prev,
        STDDEV_SAMP(complete_panel_protocol_net_fee_usd) OVER w14 AS cp_fee_sd14_prev,
        AVG(active_trading_accounts) OVER w14 AS dau_ma14_prev,
        STDDEV_SAMP(active_trading_accounts) OVER w14 AS dau_sd14_prev,
        AVG(complete_panel_active_accounts) OVER w14 AS cp_dau_ma14_prev,
        STDDEV_SAMP(complete_panel_active_accounts) OVER w14 AS cp_dau_sd14_prev,
        COUNT(*) OVER w14 AS lookback_days_cnt
    FROM daily
    WINDOW w14 AS (ORDER BY date_day RANGE BETWEEN INTERVAL 14 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING)
),
-- 计算严格向后 14 个自然日滚动 MAD (Median Absolute Deviation)
mad_calc AS (
    SELECT
        r.date_day,
        MEDIAN(ABS(p.notional_usd - r.notional_med14_prev)) AS notional_mad14_prev,
        MEDIAN(ABS(p.complete_panel_notional_usd - r.cp_notional_med14_prev)) AS cp_notional_mad14_prev
    FROM rolled r
    LEFT JOIN daily p
      ON p.date_day >= r.date_day - INTERVAL 14 DAY
     AND p.date_day < r.date_day
    GROUP BY 1
),
-- 补齐全部完整自然日 × 交易对的稠密日期序列，确保某品种在当日无成交（$0）时的负向下降贡献也可被识别！
sym_universe AS (
    SELECT DISTINCT symbol_key, display_symbol
    FROM {{ ref('dws_symbol_daily') }}
),
sym_dense AS (
    SELECT
        d.date_day,
        u.symbol_key,
        u.display_symbol,
        COALESCE(s.notional_usd, 0.0) AS notional_usd
    FROM daily d
    CROSS JOIN sym_universe u
    LEFT JOIN {{ ref('dws_symbol_daily') }} s
      ON d.date_day = s.date_day
     AND u.symbol_key = s.symbol_key
),
sym_delta AS (
    SELECT
        date_day,
        symbol_key,
        display_symbol,
        notional_usd,
        COALESCE(
            SUM(notional_usd) OVER (
                PARTITION BY symbol_key
                ORDER BY date_day
                RANGE BETWEEN INTERVAL 14 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING
            ) / 14.0,
            0.0
        ) AS sym_ma14_calendar_prev
    FROM sym_dense
),
top_driver_sym AS (
    SELECT
        date_day,
        symbol_key AS top_delta_symbol_key,
        display_symbol AS top_delta_display_symbol,
        (notional_usd - sym_ma14_calendar_prev) AS top_delta_symbol_change_usd,
        ROW_NUMBER() OVER (PARTITION BY date_day ORDER BY ABS(notional_usd - sym_ma14_calendar_prev) DESC) AS rn
    FROM sym_delta
    WHERE notional_usd > 0 OR sym_ma14_calendar_prev > 0
),
scored AS (
    SELECT
        r.date_day,
        r.is_full_calendar_day,
        r.active_trading_accounts,
        r.complete_panel_active_accounts,
        r.trade_count,
        r.notional_usd,
        r.complete_panel_notional_usd,
        r.user_total_fee_usd_known,
        r.protocol_net_fee_usd_known,
        r.complete_panel_protocol_net_fee_usd,
        r.net_funding_cashflow_usd,
        r.btc_daily_return,
        r.lookback_days_cnt,
        r.notional_ma14_prev,
        r.cp_notional_ma14_prev,
        CASE WHEN r.lookback_days_cnt >= 7 AND r.notional_sd14_prev > 0 THEN (r.notional_usd - r.notional_ma14_prev) / r.notional_sd14_prev ELSE NULL END AS notional_zscore_14d,
        CASE WHEN r.lookback_days_cnt >= 7 AND m.notional_mad14_prev > 0 THEN 0.6745 * (r.notional_usd - r.notional_med14_prev) / m.notional_mad14_prev ELSE NULL END AS notional_mad_zscore_14d,
        CASE WHEN r.lookback_days_cnt >= 7 AND r.cp_notional_sd14_prev > 0 THEN (r.complete_panel_notional_usd - r.cp_notional_ma14_prev) / r.cp_notional_sd14_prev ELSE NULL END AS cp_notional_zscore_14d,
        CASE WHEN r.lookback_days_cnt >= 7 AND m.cp_notional_mad14_prev > 0 THEN 0.6745 * (r.complete_panel_notional_usd - r.cp_notional_med14_prev) / m.cp_notional_mad14_prev ELSE NULL END AS cp_notional_mad_zscore_14d,
        CASE WHEN r.lookback_days_cnt >= 7 AND r.fee_sd14_prev > 0 THEN (r.protocol_net_fee_usd_known - r.fee_ma14_prev) / r.fee_sd14_prev ELSE NULL END AS protocol_fee_zscore_14d,
        CASE WHEN r.lookback_days_cnt >= 7 AND r.cp_fee_sd14_prev > 0 THEN (r.complete_panel_protocol_net_fee_usd - r.cp_fee_ma14_prev) / r.cp_fee_sd14_prev ELSE NULL END AS cp_protocol_fee_zscore_14d,
        CASE WHEN r.lookback_days_cnt >= 7 AND r.dau_sd14_prev > 0 THEN (r.active_trading_accounts - r.dau_ma14_prev) / r.dau_sd14_prev ELSE NULL END AS dau_zscore_14d,
        CASE WHEN r.lookback_days_cnt >= 7 AND r.cp_dau_sd14_prev > 0 THEN (r.complete_panel_active_accounts - r.cp_dau_ma14_prev) / r.cp_dau_sd14_prev ELSE NULL END AS cp_dau_zscore_14d,
        td.top_delta_symbol_key,
        td.top_delta_display_symbol,
        td.top_delta_symbol_change_usd
    FROM rolled r
    LEFT JOIN mad_calc m ON r.date_day = m.date_day
    LEFT JOIN top_driver_sym td ON r.date_day = td.date_day AND td.rn = 1
),
flagged AS (
    SELECT
        *,
        (CASE WHEN ABS(COALESCE(notional_zscore_14d, 0.0)) >= 2.5 THEN 1 ELSE 0 END
         + CASE WHEN ABS(COALESCE(protocol_fee_zscore_14d, 0.0)) >= 2.5 THEN 1 ELSE 0 END
         + CASE WHEN ABS(COALESCE(dau_zscore_14d, 0.0)) >= 2.5 THEN 1 ELSE 0 END) AS all_obs_anomaly_metric_cnt,
        (CASE WHEN ABS(COALESCE(cp_notional_zscore_14d, 0.0)) >= 2.5 THEN 1 ELSE 0 END
         + CASE WHEN ABS(COALESCE(cp_protocol_fee_zscore_14d, 0.0)) >= 2.5 THEN 1 ELSE 0 END
         + CASE WHEN ABS(COALESCE(cp_dau_zscore_14d, 0.0)) >= 2.5 THEN 1 ELSE 0 END) AS cp_anomaly_metric_cnt
    FROM scored
)
SELECT
    *,
    (all_obs_anomaly_metric_cnt >= 1) AS is_anomaly_day,
    (cp_anomaly_metric_cnt >= 1) AS is_complete_panel_anomaly_day,
    (all_obs_anomaly_metric_cnt >= 1 AND cp_anomaly_metric_cnt = 0) AS is_coverage_sensitive_anomaly,
    CASE
        WHEN all_obs_anomaly_metric_cnt >= 1 AND cp_anomaly_metric_cnt >= 1 THEN 'CONFIRMED_BOTH_PANELS'
        WHEN all_obs_anomaly_metric_cnt >= 1 AND cp_anomaly_metric_cnt = 0 THEN 'COVERAGE_SENSITIVE_ANOMALY'
        WHEN all_obs_anomaly_metric_cnt = 0 AND cp_anomaly_metric_cnt >= 1 THEN 'COMPLETE_PANEL_ONLY_ANOMALY'
        ELSE 'NORMAL'
    END AS anomaly_panel_classification,
    CASE
        WHEN all_obs_anomaly_metric_cnt >= 2 THEN 'MULTI_METRIC_ANOMALY'
        WHEN notional_zscore_14d >= 2.5 THEN 'VOLUME_SPIKE'
        WHEN notional_zscore_14d <= -2.5 THEN 'VOLUME_DROP'
        WHEN protocol_fee_zscore_14d >= 2.5 THEN 'FEE_SPIKE'
        WHEN protocol_fee_zscore_14d <= -2.5 THEN 'FEE_DROP'
        WHEN dau_zscore_14d >= 2.5 THEN 'DAU_SPIKE'
        WHEN dau_zscore_14d <= -2.5 THEN 'DAU_DROP'
        ELSE 'NORMAL'
    END AS anomaly_type,
    CASE
        WHEN cp_anomaly_metric_cnt >= 2 THEN 'MULTI_METRIC_ANOMALY'
        WHEN cp_notional_zscore_14d >= 2.5 THEN 'VOLUME_SPIKE'
        WHEN cp_notional_zscore_14d <= -2.5 THEN 'VOLUME_DROP'
        WHEN cp_protocol_fee_zscore_14d >= 2.5 THEN 'FEE_SPIKE'
        WHEN cp_protocol_fee_zscore_14d <= -2.5 THEN 'FEE_DROP'
        WHEN cp_dau_zscore_14d >= 2.5 THEN 'DAU_SPIKE'
        WHEN cp_dau_zscore_14d <= -2.5 THEN 'DAU_DROP'
        ELSE 'NORMAL'
    END AS complete_panel_anomaly_type
FROM flagged
ORDER BY date_day
