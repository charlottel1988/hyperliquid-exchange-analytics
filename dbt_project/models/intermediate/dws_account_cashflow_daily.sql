SELECT
    t.transfer_date_utc AS date_day,
    t.account_address,
    a.sampling_stratum,
    t.transfer_category,
    t.ledger_type,
    t.raw_token,
    t.valuation_status,
    COUNT(*) AS transfer_count,
    SUM(COALESCE(t.raw_amount, 0.0)) AS raw_amount_sum,
    SUM(COALESCE(t.amount_usd, 0.0)) AS amount_usd_known,
    SUM(t.external_net_flow_usd) AS external_net_flow_usd,
    SUM(t.transfer_fee_native) AS transfer_fee_native_sum
FROM {{ ref('fact_transfers') }} t
LEFT JOIN {{ ref('dim_account') }} a ON t.account_address = a.account_address
GROUP BY 1, 2, 3, 4, 5, 6, 7
