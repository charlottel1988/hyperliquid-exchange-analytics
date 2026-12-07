-- 业务核对测试 6：未定价非美元手续费记录严禁被静默赋值为 0 或伪造估值
SELECT trade_pk, fee_token, fee_native, fee_usd, fee_valuation_status
FROM {{ ref('fact_trades') }}
WHERE fee_valuation_status = 'UNPRICED_MISSING_HISTORICAL_PX'
  AND fee_usd IS NOT NULL
