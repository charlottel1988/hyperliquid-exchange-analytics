-- 业务核对测试 4：ads_account_retention 留存率必须在 [0, 1] 区间，且 week_offset=0 在有效分母>0时必须等于 1.0
SELECT cohort_week, week_offset, eligible_cohort_size, retained_accounts, retention_rate
FROM {{ ref('ads_account_retention') }}
WHERE (retention_rate IS NOT NULL AND (retention_rate < 0.0 OR retention_rate > 1.0))
   OR (week_offset = 0 AND eligible_cohort_size > 0 AND ABS(retention_rate - 1.0) > 1e-9)
   OR retained_accounts > eligible_cohort_size
