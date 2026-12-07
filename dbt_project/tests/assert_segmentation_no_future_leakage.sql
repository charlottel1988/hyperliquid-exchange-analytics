-- 业务核对测试 5：Point-in-Time 分层严禁出现未来信息泄露（pit_last_trade_date 绝不能晚于 as_of_date）
SELECT as_of_date, account_address, pit_last_trade_date, pit_first_observed_trade_date, pit_recency_days
FROM {{ ref('ads_account_segmentation') }}
WHERE pit_last_trade_date > as_of_date
   OR pit_first_observed_trade_date > as_of_date
   OR pit_recency_days < 0
