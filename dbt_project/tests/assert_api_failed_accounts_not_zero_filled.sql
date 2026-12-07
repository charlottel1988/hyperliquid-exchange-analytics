-- 业务核对测试 7：API_FAILED 账户严禁在 dim_account 或 ads_account_segmentation 中被静默填零
SELECT account_address, fills_api_status, total_observed_trades, total_observed_notional_usd
FROM {{ ref('dim_account') }}
WHERE fills_api_status = 'API_FAILED'
  AND (total_observed_trades IS NOT NULL OR total_observed_notional_usd IS NOT NULL)
