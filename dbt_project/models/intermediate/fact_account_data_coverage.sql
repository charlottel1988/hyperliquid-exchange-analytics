SELECT
    a.account_address,
    a.sampling_stratum,
    a.account_source,
    a.in_pilot_20,
    c.requested_start_ts_utc,
    c.requested_end_ts_utc,
    c.requested_start_date,
    c.requested_end_date,
    c.collected_at_utc,
    -- Fills 独立完整性与 6 态分类
    c.fills_api_status,
    c.fills_pages,
    c.fills_raw_rows,
    c.fills_unique_rows,
    c.fills_dup_rows,
    c.fills_eff_start_ts_utc,
    c.fills_eff_end_ts_utc,
    c.fills_eff_span_days,
    c.fills_no_progress_stop,
    c.is_fill_truncated,
    -- Funding 独立完整性与 6 态分类
    c.funding_api_status,
    c.funding_pages,
    c.funding_raw_rows,
    c.funding_unique_rows,
    c.funding_dup_rows,
    c.funding_eff_start_ts_utc,
    c.funding_eff_end_ts_utc,
    c.funding_eff_span_days,
    c.funding_no_progress_stop,
    c.funding_hit_cap,
    -- Transfers / Ledger 独立完整性与 6 态分类
    c.ledger_api_status,
    c.ledger_pages,
    c.ledger_raw_rows,
    c.ledger_unique_rows,
    c.ledger_dup_rows,
    c.ledger_eff_start_ts_utc,
    c.ledger_eff_end_ts_utc,
    c.ledger_eff_span_days,
    c.ledger_no_progress_stop,
    c.ledger_hit_cap,
    -- 账户级综合覆盖状态（区分完全成功/部分成功/API失败/无进展终止/硬截断/真实零活动）
    CASE
        WHEN c.fills_api_status = 'API_FAILED' THEN 'API_FAILED'
        WHEN c.fills_api_status = 'PARTIAL_SUCCESS' THEN 'PARTIAL_SUCCESS_FILLS'
        WHEN c.fills_api_status = 'NO_PROGRESS_STOP' THEN 'NO_PROGRESS_STOP'
        WHEN c.fills_api_status = 'HARD_CAP_TRUNCATED' OR c.is_fill_truncated THEN 'ACTIVE_TRUNCATED_10K_CAP'
        WHEN c.fills_api_status = 'NO_ACTIVITY' AND c.funding_api_status = 'NO_ACTIVITY' AND c.ledger_api_status = 'NO_ACTIVITY' THEN 'NO_ACTIVITY_IN_WINDOW'
        WHEN c.fills_api_status = 'NO_ACTIVITY' AND (c.funding_api_status = 'API_FAILED' OR c.ledger_api_status = 'API_FAILED') THEN 'PARTIAL_SUCCESS_NON_FILL_FAILED'
        WHEN c.fills_api_status = 'NO_ACTIVITY' THEN 'NO_TRADES_ONLY_FUNDING_OR_LEDGER'
        WHEN c.funding_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') OR c.ledger_api_status IN ('API_FAILED', 'PARTIAL_SUCCESS') THEN 'PARTIAL_SUCCESS_NON_FILL_FAILED'
        ELSE 'ACTIVE_COMPLETE_HISTORY'
    END AS coverage_status,
    -- 长期分析资格：严格要求 fills 分页完整（无截断、无失败、无无进展终止）且 funding 未失败
    (
        c.fills_api_status IN ('COMPLETE_SUCCESS', 'NO_ACTIVITY')
        AND NOT c.is_fill_truncated
        AND NOT c.fills_no_progress_stop
        AND c.funding_api_status NOT IN ('API_FAILED', 'PARTIAL_SUCCESS')
    ) AS eligible_long_window_analysis,
    -- 短期 7 天分析资格：fills 成功或部分/截断但具备 >= 7 天有效覆盖窗口
    (
        c.fills_api_status IN ('COMPLETE_SUCCESS', 'HARD_CAP_TRUNCATED')
        AND (NOT c.is_fill_truncated OR c.fills_eff_span_days >= 7.0)
    ) AS eligible_short_window_7d
FROM {{ ref('stg_accounts') }} a
INNER JOIN {{ ref('stg_account_coverage') }} c
  ON a.account_address = c.account_address
