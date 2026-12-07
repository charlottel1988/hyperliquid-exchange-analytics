-- ADS 手续费结构、分子分母对齐双费率、Maker 返佣、Builder Fee 与估值覆盖率集市
WITH base AS (
    SELECT
        date_day,
        market_type,
        sampling_stratum,
        SUM(trade_count) AS trade_count,
        SUM(fee_rate_eligible_trades) AS fee_rate_eligible_trades,
        SUM(taker_trades) AS taker_trades,
        SUM(maker_trades) AS maker_trades,
        SUM(rebate_trades) AS rebate_trades,
        SUM(builder_fee_trades) AS builder_fee_trades,
        SUM(CASE WHEN fee_valuation_status = 'UNPRICED_MISSING_HISTORICAL_PX' THEN trade_count ELSE 0 END) AS unpriced_fee_trades,
        SUM(notional_usd) AS notional_usd,
        SUM(fee_rate_eligible_notional_usd) AS fee_rate_eligible_notional_usd,
        SUM(fee_usd_known) AS user_total_fee_usd_known,
        SUM(protocol_net_fee_usd_known) AS protocol_net_fee_usd_known,
        SUM(fee_rate_eligible_total_fee_usd) AS fee_rate_eligible_total_fee_usd,
        SUM(fee_rate_eligible_protocol_net_fee_usd) AS fee_rate_eligible_protocol_net_fee_usd,
        SUM(gross_fee_paid_usd) AS gross_fee_paid_usd,
        SUM(maker_rebate_usd) AS maker_rebate_usd,
        SUM(builder_fee_usd) AS builder_fee_usd,
        COUNT(DISTINCT account_address) AS active_accounts
    FROM {{ ref('dws_account_fee_daily') }}
    GROUP BY 1, 2, 3
)
SELECT
    date_day,
    market_type,
    sampling_stratum,
    active_accounts,
    trade_count,
    fee_rate_eligible_trades,
    taker_trades,
    maker_trades,
    rebate_trades,
    builder_fee_trades,
    unpriced_fee_trades,
    CASE WHEN trade_count > 0 THEN 1.0 - (CAST(unpriced_fee_trades AS DOUBLE) / trade_count) ELSE 1.0 END AS fee_valuation_coverage_rate,
    notional_usd,
    fee_rate_eligible_notional_usd,
    user_total_fee_usd_known,
    protocol_net_fee_usd_known,
    fee_rate_eligible_total_fee_usd,
    fee_rate_eligible_protocol_net_fee_usd,
    gross_fee_paid_usd,
    maker_rebate_usd,
    builder_fee_usd,
    -- 严格分子分母对齐：仅基于 is_fee_rate_eligible 笔数计算用户总费率与协议净费率 (bps)，分母为 0 时返回 NULL
    CASE WHEN fee_rate_eligible_notional_usd > 0 THEN (fee_rate_eligible_total_fee_usd / fee_rate_eligible_notional_usd) * 10000.0 ELSE NULL END AS effective_user_total_fee_bps,
    CASE WHEN fee_rate_eligible_notional_usd > 0 THEN (fee_rate_eligible_protocol_net_fee_usd / fee_rate_eligible_notional_usd) * 10000.0 ELSE NULL END AS effective_protocol_net_fee_bps,
    CASE WHEN gross_fee_paid_usd > 0 THEN maker_rebate_usd / gross_fee_paid_usd ELSE 0.0 END AS rebate_to_gross_fee_ratio
FROM base
ORDER BY date_day, market_type, sampling_stratum
