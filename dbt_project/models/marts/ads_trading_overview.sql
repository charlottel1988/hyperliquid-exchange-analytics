-- ADS 交易经营总览集市（Phase 2 验收修复：双口径「全部观察样本 vs 固定完整样本」+ 完整自然日标记 + 分子分母对齐双费率）
WITH window_bounds AS (
    SELECT
        MIN(requested_start_date) AS min_req_date,
        MAX(requested_end_date) AS max_req_date
    FROM {{ ref('fact_account_data_coverage') }}
),
daily_acc AS (
    SELECT
        date_day,
        -- 口径 A：全部观察样本（All Observed Accounts，含高频截断户与部分成功户）
        COUNT(DISTINCT account_address) FILTER (WHERE trade_count > 0) AS active_trading_accounts,
        SUM(trade_count) AS trade_count,
        SUM(notional_usd) AS notional_usd,
        SUM(unpriced_notional_trades) AS unpriced_notional_trades,
        SUM(perp_notional_usd) AS perp_notional_usd,
        SUM(hip3_notional_usd) AS hip3_notional_usd,
        SUM(spot_notional_usd) AS spot_notional_usd,
        SUM(taker_notional_usd) AS taker_notional_usd,
        SUM(maker_notional_usd) AS maker_notional_usd,
        SUM(fee_usd_known) AS user_total_fee_usd_known,
        SUM(protocol_net_fee_usd_known) AS protocol_net_fee_usd_known,
        SUM(gross_fee_paid_usd) AS gross_fee_paid_usd,
        SUM(maker_rebate_usd) AS maker_rebate_usd,
        SUM(builder_fee_usd) AS builder_fee_usd,
        SUM(unpriced_fee_trades) AS unpriced_fee_trades,
        SUM(fee_rate_eligible_notional_usd) AS fee_rate_eligible_notional_usd,
        SUM(fee_rate_eligible_total_fee_usd) AS fee_rate_eligible_total_fee_usd,
        SUM(fee_rate_eligible_protocol_net_fee_usd) AS fee_rate_eligible_protocol_net_fee_usd,
        SUM(closed_pnl_usdc) AS closed_pnl_usdc,
        SUM(net_funding_cashflow_usd) AS net_funding_cashflow_usd,
        SUM(external_deposit_usd) AS external_deposit_usd,
        SUM(external_withdrawal_usd) AS external_withdrawal_usd,
        SUM(external_net_flow_usd) AS external_net_flow_usd,
        -- 口径 B：固定完整历史样本（Fixed Complete Panel：严格仅纳入 eligible_long_window_analysis = TRUE 账户）
        COUNT(DISTINCT account_address) FILTER (WHERE trade_count > 0 AND eligible_long_window_analysis) AS complete_panel_active_accounts,
        SUM(trade_count) FILTER (WHERE eligible_long_window_analysis) AS complete_panel_trade_count,
        SUM(notional_usd) FILTER (WHERE eligible_long_window_analysis) AS complete_panel_notional_usd,
        SUM(fee_usd_known) FILTER (WHERE eligible_long_window_analysis) AS complete_panel_user_fee_usd,
        SUM(protocol_net_fee_usd_known) FILTER (WHERE eligible_long_window_analysis) AS complete_panel_protocol_net_fee_usd
    FROM {{ ref('dws_account_daily') }}
    GROUP BY 1
),
daily_sym AS (
    SELECT date_day, COUNT(DISTINCT symbol_key) AS active_symbols
    FROM {{ ref('dws_symbol_daily') }}
    GROUP BY 1
),
joined AS (
    SELECT
        d.date_day,
        d.week_start_date,
        d.month_start_date,
        d.is_weekend,
        -- 明确标识首尾残缺自然日，禁止与完整 24h UTC 自然日直接环比比较
        (d.date_day > wb.min_req_date AND d.date_day < wb.max_req_date) AS is_full_calendar_day,
        d.btc_close_usd,
        d.btc_daily_return,
        COALESCE(a.active_trading_accounts, 0) AS active_trading_accounts,
        COALESCE(a.complete_panel_active_accounts, 0) AS complete_panel_active_accounts,
        COALESCE(s.active_symbols, 0) AS active_symbols,
        COALESCE(a.trade_count, 0) AS trade_count,
        COALESCE(a.complete_panel_trade_count, 0) AS complete_panel_trade_count,
        COALESCE(a.notional_usd, 0.0) AS notional_usd,
        COALESCE(a.complete_panel_notional_usd, 0.0) AS complete_panel_notional_usd,
        COALESCE(a.unpriced_notional_trades, 0) AS unpriced_notional_trades,
        COALESCE(a.perp_notional_usd, 0.0) AS perp_notional_usd,
        COALESCE(a.hip3_notional_usd, 0.0) AS hip3_notional_usd,
        COALESCE(a.spot_notional_usd, 0.0) AS spot_notional_usd,
        COALESCE(a.taker_notional_usd, 0.0) AS taker_notional_usd,
        COALESCE(a.maker_notional_usd, 0.0) AS maker_notional_usd,
        CASE WHEN COALESCE(a.notional_usd, 0.0) > 0 THEN a.taker_notional_usd / a.notional_usd ELSE NULL END AS taker_volume_share,
        COALESCE(a.user_total_fee_usd_known, 0.0) AS user_total_fee_usd_known,
        COALESCE(a.protocol_net_fee_usd_known, 0.0) AS protocol_net_fee_usd_known,
        COALESCE(a.fee_rate_eligible_notional_usd, 0.0) AS fee_rate_eligible_notional_usd,
        COALESCE(a.fee_rate_eligible_total_fee_usd, 0.0) AS fee_rate_eligible_total_fee_usd,
        COALESCE(a.fee_rate_eligible_protocol_net_fee_usd, 0.0) AS fee_rate_eligible_protocol_net_fee_usd,
        COALESCE(a.complete_panel_user_fee_usd, 0.0) AS complete_panel_user_fee_usd,
        COALESCE(a.complete_panel_protocol_net_fee_usd, 0.0) AS complete_panel_protocol_net_fee_usd,
        COALESCE(a.gross_fee_paid_usd, 0.0) AS gross_fee_paid_usd,
        COALESCE(a.maker_rebate_usd, 0.0) AS maker_rebate_usd,
        COALESCE(a.builder_fee_usd, 0.0) AS builder_fee_usd,
        COALESCE(a.unpriced_fee_trades, 0) AS unpriced_fee_trades,
        CASE WHEN COALESCE(a.trade_count, 0) > 0 THEN 1.0 - (CAST(a.unpriced_fee_trades AS DOUBLE) / a.trade_count) ELSE 1.0 END AS fee_valuation_coverage_rate,
        CASE WHEN COALESCE(a.trade_count, 0) > 0 THEN 1.0 - (CAST(a.unpriced_notional_trades AS DOUBLE) / a.trade_count) ELSE 1.0 END AS notional_valuation_coverage_rate,
        -- 严格分子分母对齐的双有效费率（bps），分母为 0 时返回 NULL
        CASE WHEN COALESCE(a.fee_rate_eligible_notional_usd, 0.0) > 0 THEN (a.fee_rate_eligible_total_fee_usd / a.fee_rate_eligible_notional_usd) * 10000.0 ELSE NULL END AS effective_user_total_fee_bps,
        CASE WHEN COALESCE(a.fee_rate_eligible_notional_usd, 0.0) > 0 THEN (a.fee_rate_eligible_protocol_net_fee_usd / a.fee_rate_eligible_notional_usd) * 10000.0 ELSE NULL END AS effective_protocol_net_fee_bps,
        COALESCE(a.closed_pnl_usdc, 0.0) AS closed_pnl_usdc,
        COALESCE(a.net_funding_cashflow_usd, 0.0) AS net_funding_cashflow_usd,
        COALESCE(a.external_deposit_usd, 0.0) AS external_deposit_usd,
        COALESCE(a.external_withdrawal_usd, 0.0) AS external_withdrawal_usd,
        COALESCE(a.external_net_flow_usd, 0.0) AS external_net_flow_usd
    FROM {{ ref('dim_date') }} d
    CROSS JOIN window_bounds wb
    LEFT JOIN daily_acc a ON d.date_day = a.date_day
    LEFT JOIN daily_sym s ON d.date_day = s.date_day
)
SELECT
    *,
    AVG(notional_usd) OVER (ORDER BY date_day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS notional_usd_ma7,
    AVG(complete_panel_notional_usd) OVER (ORDER BY date_day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS complete_panel_notional_ma7
FROM joined
ORDER BY date_day
