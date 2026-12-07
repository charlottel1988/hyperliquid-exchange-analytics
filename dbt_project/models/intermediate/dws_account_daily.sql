-- DWS 账户日级汇总（严格保留已估值美元成交额、分子分母对齐费率基准及协议净手续费）
WITH tr AS (
    SELECT
        trade_date_utc AS date_day,
        account_address,
        COUNT(*) AS trade_count,
        COUNT(*) FILTER (WHERE market_type = 'PERP') AS perp_trade_count,
        COUNT(*) FILTER (WHERE market_type = 'PERP_HIP3') AS hip3_trade_count,
        COUNT(*) FILTER (WHERE market_type = 'SPOT') AS spot_trade_count,
        COUNT(DISTINCT symbol_key) AS distinct_symbols,
        SUM(COALESCE(notional_usd, 0.0)) AS notional_usd,
        COUNT(*) FILTER (WHERE notional_usd IS NULL) AS unpriced_notional_trades,
        SUM(COALESCE(notional_usd, 0.0)) FILTER (WHERE market_type = 'PERP') AS perp_notional_usd,
        SUM(COALESCE(notional_usd, 0.0)) FILTER (WHERE market_type = 'PERP_HIP3') AS hip3_notional_usd,
        SUM(COALESCE(notional_usd, 0.0)) FILTER (WHERE market_type = 'SPOT') AS spot_notional_usd,
        SUM(COALESCE(notional_usd, 0.0)) FILTER (WHERE is_taker) AS taker_notional_usd,
        SUM(COALESCE(notional_usd, 0.0)) FILTER (WHERE NOT is_taker) AS maker_notional_usd,
        SUM(COALESCE(fee_usd, 0.0)) AS fee_usd_known,
        SUM(COALESCE(protocol_net_fee_usd, 0.0)) AS protocol_net_fee_usd_known,
        SUM(COALESCE(gross_fee_paid_usd, 0.0)) AS gross_fee_paid_usd,
        SUM(COALESCE(maker_rebate_usd, 0.0)) AS maker_rebate_usd,
        SUM(builder_fee_usd) AS builder_fee_usd,
        COUNT(*) FILTER (WHERE fee_valuation_status = 'UNPRICED_MISSING_HISTORICAL_PX') AS unpriced_fee_trades,
        -- 严格分子分母对齐（仅统计 fee_usd 与 notional_usd 同时完成可靠估值的记录）
        SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible) AS fee_rate_eligible_notional_usd,
        SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible) AS fee_rate_eligible_total_fee_usd,
        SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible) AS fee_rate_eligible_protocol_net_fee_usd,
        SUM(closed_pnl_usdc) AS closed_pnl_usdc
    FROM {{ ref('fact_trades') }}
    GROUP BY 1, 2
),
fn AS (
    SELECT
        funding_date_utc AS date_day,
        account_address,
        COUNT(*) AS funding_events,
        SUM(funding_cashflow_usd) AS net_funding_cashflow_usd,
        SUM(funding_received_usd) AS funding_received_usd,
        SUM(funding_paid_usd) AS funding_paid_usd
    FROM {{ ref('fact_funding') }}
    GROUP BY 1, 2
),
cf AS (
    SELECT
        transfer_date_utc AS date_day,
        account_address,
        COUNT(*) AS transfer_events,
        SUM(external_net_flow_usd) AS external_net_flow_usd,
        SUM(CASE WHEN transfer_category = 'EXTERNAL_DEPOSIT' THEN COALESCE(amount_usd, 0.0) ELSE 0.0 END) AS external_deposit_usd,
        SUM(CASE WHEN transfer_category = 'EXTERNAL_WITHDRAWAL' THEN ABS(COALESCE(amount_usd, 0.0)) ELSE 0.0 END) AS external_withdrawal_usd
    FROM {{ ref('fact_transfers') }}
    GROUP BY 1, 2
),
keys AS (
    SELECT date_day, account_address FROM tr
    UNION
    SELECT date_day, account_address FROM fn
    UNION
    SELECT date_day, account_address FROM cf
)
SELECT
    k.date_day,
    k.account_address,
    a.sampling_stratum,
    a.is_fill_truncated,
    a.eligible_long_window_analysis,
    COALESCE(t.trade_count, 0) AS trade_count,
    COALESCE(t.perp_trade_count, 0) AS perp_trade_count,
    COALESCE(t.hip3_trade_count, 0) AS hip3_trade_count,
    COALESCE(t.spot_trade_count, 0) AS spot_trade_count,
    COALESCE(t.distinct_symbols, 0) AS distinct_symbols,
    COALESCE(t.notional_usd, 0.0) AS notional_usd,
    COALESCE(t.unpriced_notional_trades, 0) AS unpriced_notional_trades,
    COALESCE(t.perp_notional_usd, 0.0) AS perp_notional_usd,
    COALESCE(t.hip3_notional_usd, 0.0) AS hip3_notional_usd,
    COALESCE(t.spot_notional_usd, 0.0) AS spot_notional_usd,
    COALESCE(t.taker_notional_usd, 0.0) AS taker_notional_usd,
    COALESCE(t.maker_notional_usd, 0.0) AS maker_notional_usd,
    COALESCE(t.fee_usd_known, 0.0) AS fee_usd_known,
    COALESCE(t.protocol_net_fee_usd_known, 0.0) AS protocol_net_fee_usd_known,
    COALESCE(t.gross_fee_paid_usd, 0.0) AS gross_fee_paid_usd,
    COALESCE(t.maker_rebate_usd, 0.0) AS maker_rebate_usd,
    COALESCE(t.builder_fee_usd, 0.0) AS builder_fee_usd,
    COALESCE(t.unpriced_fee_trades, 0) AS unpriced_fee_trades,
    COALESCE(t.fee_rate_eligible_notional_usd, 0.0) AS fee_rate_eligible_notional_usd,
    COALESCE(t.fee_rate_eligible_total_fee_usd, 0.0) AS fee_rate_eligible_total_fee_usd,
    COALESCE(t.fee_rate_eligible_protocol_net_fee_usd, 0.0) AS fee_rate_eligible_protocol_net_fee_usd,
    COALESCE(t.closed_pnl_usdc, 0.0) AS closed_pnl_usdc,
    COALESCE(f.funding_events, 0) AS funding_events,
    COALESCE(f.net_funding_cashflow_usd, 0.0) AS net_funding_cashflow_usd,
    COALESCE(f.funding_received_usd, 0.0) AS funding_received_usd,
    COALESCE(f.funding_paid_usd, 0.0) AS funding_paid_usd,
    COALESCE(c.transfer_events, 0) AS transfer_events,
    COALESCE(c.external_deposit_usd, 0.0) AS external_deposit_usd,
    COALESCE(c.external_withdrawal_usd, 0.0) AS external_withdrawal_usd,
    COALESCE(c.external_net_flow_usd, 0.0) AS external_net_flow_usd
FROM keys k
LEFT JOIN {{ ref('dim_account') }} a ON k.account_address = a.account_address
LEFT JOIN tr t ON k.date_day = t.date_day AND k.account_address = t.account_address
LEFT JOIN fn f ON k.date_day = f.date_day AND k.account_address = f.account_address
LEFT JOIN cf c ON k.date_day = c.date_day AND k.account_address = c.account_address
