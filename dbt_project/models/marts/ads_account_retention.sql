-- ADS 周度 Cohort 交易留存集市（Phase 4 口径修正：使用账户最后一个完整观察自然日 last_full_obs_date 计算有效分母，严格处理首尾残缺日与右侧截断）
WITH eligible_accounts AS (
    SELECT
        account_address,
        sampling_stratum,
        first_observed_cohort_week AS cohort_week,
        CAST(requested_start_date + INTERVAL 1 DAY AS DATE) AS first_full_obs_date,
        -- 账户最后一个完整观察自然日（剔除采集尾日 2026-12-03 残缺 UTC 天）
        CAST(requested_end_date - INTERVAL 1 DAY AS DATE) AS last_full_obs_date
    FROM {{ ref('dws_account_lifecycle') }}
    WHERE eligible_long_window_analysis = TRUE
      AND first_observed_cohort_week IS NOT NULL
),
offsets AS (
    SELECT CAST(gs AS INTEGER) AS week_offset
    FROM GENERATE_SERIES(0, 25, 1) AS t(gs)
),
-- 按账户最后一个完整观察自然日逐户判定该账户在每个 week_offset 是否满足完整 7 天右侧观察期
account_offset_eligibility AS (
    SELECT
        e.account_address,
        e.cohort_week,
        o.week_offset,
        CAST(e.cohort_week + CAST(o.week_offset * 7 AS INTEGER) * INTERVAL 1 DAY AS DATE) AS target_week_start,
        CAST(e.cohort_week + CAST(o.week_offset * 7 + 6 AS INTEGER) * INTERVAL 1 DAY AS DATE) AS target_week_end,
        e.last_full_obs_date,
        -- 只有账户最后一个完整观察自然日 >= 目标周最后一天，才算完成完整周观测（非右侧截断）
        (CAST(e.cohort_week + CAST(o.week_offset * 7 + 6 AS INTEGER) * INTERVAL 1 DAY AS DATE) <= e.last_full_obs_date) AS is_fully_observed_for_offset
    FROM eligible_accounts e
    CROSS JOIN offsets o
    WHERE CAST(e.cohort_week + CAST(o.week_offset * 7 AS INTEGER) * INTERVAL 1 DAY AS DATE) <= e.last_full_obs_date
),
weekly_activity AS (
    SELECT DISTINCT
        e.account_address,
        e.cohort_week,
        CAST(DATE_DIFF('day', e.cohort_week, DATE_TRUNC('week', d.date_day)) / 7 AS INTEGER) AS week_offset
    FROM eligible_accounts e
    INNER JOIN {{ ref('dws_account_daily') }} d
      ON e.account_address = d.account_address
     AND d.trade_count > 0
     AND d.date_day <= e.last_full_obs_date
    WHERE DATE_TRUNC('week', d.date_day) >= e.cohort_week
)
SELECT
    ao.cohort_week,
    ao.week_offset,
    MIN(ao.target_week_start) AS target_week_start,
    -- 初始 Cohort 总规模（全部进入该周的合格账户）
    COUNT(DISTINCT ao.account_address) AS total_cohort_accounts_reached,
    -- 满足完整 7 天右侧观察期的有效分母（按 last_full_obs_date 逐户核验）
    COUNT(DISTINCT ao.account_address) FILTER (WHERE ao.is_fully_observed_for_offset) AS eligible_cohort_size,
    -- 在有效分母中于第 N 周发生交易的留存账户数
    COUNT(DISTINCT wa.account_address) FILTER (WHERE ao.is_fully_observed_for_offset) AS retained_accounts,
    -- 留存率（严格仅在有效分母 > 0 时计算；右侧未满 7 天观察期的记录标为 is_fully_right_censored = TRUE）
    CASE
        WHEN COUNT(DISTINCT ao.account_address) FILTER (WHERE ao.is_fully_observed_for_offset) > 0
        THEN CAST(COUNT(DISTINCT wa.account_address) FILTER (WHERE ao.is_fully_observed_for_offset) AS DOUBLE)
             / COUNT(DISTINCT ao.account_address) FILTER (WHERE ao.is_fully_observed_for_offset)
        ELSE NULL
    END AS retention_rate,
    (COUNT(DISTINCT ao.account_address) FILTER (WHERE NOT ao.is_fully_observed_for_offset) > 0) AS has_right_censored_accounts,
    (COUNT(DISTINCT ao.account_address) FILTER (WHERE ao.is_fully_observed_for_offset) = 0) AS is_fully_right_censored,
    'FIRST_OBSERVED_TRADE_WEEK_NOT_REGISTRATION' AS cohort_definition
FROM account_offset_eligibility ao
LEFT JOIN weekly_activity wa
  ON ao.account_address = wa.account_address
 AND ao.cohort_week = wa.cohort_week
 AND ao.week_offset = wa.week_offset
GROUP BY 1, 2
ORDER BY 1, 2
