-- DWS 账户手续费日级汇总（严格分子分母对齐，同时输出用户总费率与协议净费率）
SELECT
    t.trade_date_utc AS date_day,
    t.account_address,
    a.sampling_stratum,
    t.market_type,
    t.fee_token,
    t.fee_valuation_status,
    COUNT(*) AS trade_count,
    COUNT(*) FILTER (WHERE t.is_taker) AS taker_trades,
    COUNT(*) FILTER (WHERE NOT t.is_taker) AS maker_trades,
    COUNT(*) FILTER (WHERE t.is_maker_rebate) AS rebate_trades,
    COUNT(*) FILTER (WHERE t.has_builder_fee) AS builder_fee_trades,
    COUNT(*) FILTER (WHERE t.is_fee_rate_eligible) AS fee_rate_eligible_trades,
    SUM(COALESCE(t.notional_usd, 0.0)) AS notional_usd,
    SUM(COALESCE(t.notional_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible) AS fee_rate_eligible_notional_usd,
    SUM(t.fee_native) AS fee_native_sum,
    SUM(COALESCE(t.fee_usd, 0.0)) AS fee_usd_known,
    SUM(COALESCE(t.protocol_net_fee_usd, 0.0)) AS protocol_net_fee_usd_known,
    SUM(COALESCE(t.fee_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible) AS fee_rate_eligible_total_fee_usd,
    SUM(COALESCE(t.protocol_net_fee_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible) AS fee_rate_eligible_protocol_net_fee_usd,
    SUM(COALESCE(t.gross_fee_paid_usd, 0.0)) AS gross_fee_paid_usd,
    SUM(COALESCE(t.maker_rebate_usd, 0.0)) AS maker_rebate_usd,
    SUM(t.builder_fee_usd) AS builder_fee_usd,
    -- 严格分子分母同样本对齐的用户总有效费率 (bps) 与协议净有效费率 (bps)
    CASE
        WHEN SUM(COALESCE(t.notional_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible) > 0
        THEN (SUM(COALESCE(t.fee_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible)
              / SUM(COALESCE(t.notional_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible)) * 10000.0
        ELSE NULL
    END AS effective_user_total_fee_bps,
    CASE
        WHEN SUM(COALESCE(t.notional_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible) > 0
        THEN (SUM(COALESCE(t.protocol_net_fee_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible)
              / SUM(COALESCE(t.notional_usd, 0.0)) FILTER (WHERE t.is_fee_rate_eligible)) * 10000.0
        ELSE NULL
    END AS effective_protocol_net_fee_bps
FROM {{ ref('fact_trades') }} t
LEFT JOIN {{ ref('dim_account') }} a ON t.account_address = a.account_address
GROUP BY 1, 2, 3, 4, 5, 6
