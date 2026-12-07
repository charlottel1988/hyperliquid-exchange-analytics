SELECT
    t.trade_date_utc AS date_day,
    t.symbol_key,
    MAX(t.display_symbol) AS display_symbol,
    MAX(t.market_type) AS market_type,
    COUNT(*) AS trade_count,
    COUNT(DISTINCT t.account_address) AS active_accounts,
    COUNT(DISTINCT t.account_address) FILTER (WHERE a.eligible_long_window_analysis) AS active_complete_accounts,
    SUM(COALESCE(t.notional_usd, 0.0)) AS notional_usd,
    COUNT(*) FILTER (WHERE t.notional_usd IS NULL) AS unpriced_notional_trades,
    SUM(COALESCE(t.notional_usd, 0.0)) FILTER (WHERE t.is_taker) AS taker_notional_usd,
    SUM(COALESCE(t.notional_usd, 0.0)) FILTER (WHERE NOT t.is_taker) AS maker_notional_usd,
    SUM(COALESCE(t.fee_usd, 0.0)) AS fee_usd_known,
    SUM(COALESCE(t.protocol_net_fee_usd, 0.0)) AS protocol_net_fee_usd_known,
    SUM(COALESCE(t.gross_fee_paid_usd, 0.0)) AS gross_fee_paid_usd,
    SUM(COALESCE(t.maker_rebate_usd, 0.0)) AS maker_rebate_usd,
    SUM(t.builder_fee_usd) AS builder_fee_usd,
    COUNT(*) FILTER (WHERE t.fee_valuation_status = 'UNPRICED_MISSING_HISTORICAL_PX') AS unpriced_fee_trades,
    SUM(t.closed_pnl_usdc) AS closed_pnl_usdc
FROM {{ ref('fact_trades') }} t
LEFT JOIN {{ ref('dim_account') }} a ON t.account_address = a.account_address
GROUP BY 1, 2
