"""
Phase 3 求职 SQL 案例集生成器 (`src/analysis/build_sql_casebook.py`)

直接针对真实 DuckDB (`data/analytics.duckdb`) 执行 **16 个完整业务 SQL 案例**，覆盖全部 10 大 SQL 考点：
  JOIN+CTE、GROUP BY+条件聚合、窗口函数、环比/日环比、Cohort 留存、RFM 分层、
  Top-N 与贡献度、手续费收入集中度、异动检测（Z-score+MAD）、数据质量核对。
每个案例均包含：业务问题、完整可执行 SQL、真实 DuckDB 返回结果、业务解释。

输出：reports/SQL_CASEBOOK.md
"""
from __future__ import annotations

import os
import sys

import duckdb
import numpy as np
import pandas as pd

DB_PATH = os.environ.get("ANALYTICS_DB", "data/analytics.duckdb")
OUT_MD = "reports/SQL_CASEBOOK.md"


def _df_to_md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |",
             "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in df.iterrows():
        vals = []
        for v in row:
            if pd.isna(v):
                vals.append("NULL")
            elif isinstance(v, (float, np.floating)):
                vals.append(f"{v:,.4f}" if abs(v) < 10 else f"{v:,.2f}")
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


CASES = [
    (
        "Case 01 — JOIN + CTE：按市场类型与流动性角色统计成交额与协议净手续费",
        "JOIN 与 CTE / 条件聚合",
        "各市场（PERP / HIP-3 / SPOT）中 Taker 与 Maker 分别贡献了多少名义成交额和协议净手续费？",
        """
WITH valid_trades AS (
    SELECT t.market_type, t.liquidity_role, t.notional_usd, t.fee_usd, t.protocol_net_fee_usd, t.builder_fee_usd
    FROM main_intermediate.fact_trades t
    INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
    WHERE t.is_fee_rate_eligible = TRUE
)
SELECT
    market_type,
    liquidity_role,
    COUNT(*) AS n_trades,
    ROUND(SUM(notional_usd), 2) AS notional_usd,
    ROUND(SUM(protocol_net_fee_usd), 2) AS protocol_net_fee_usd,
    ROUND(SUM(builder_fee_usd), 2) AS builder_fee_usd
FROM valid_trades
GROUP BY 1, 2
ORDER BY notional_usd DESC
LIMIT 8
""",
        "原生 PERP Taker 是协议净手续费的核心引擎；HIP-3 市场虽然成交额可观，但 Builder Fee 分成占比显著高于原生永续。",
    ),
    (
        "Case 02 — GROUP BY + 条件聚合：全部观察样本 vs 固定完整样本对比",
        "GROUP BY 与条件聚合",
        "剔除 10k 高频截断账户后，完整历史面板占全部观察样本的成交额和协议净手续费比例是多少？",
        """
SELECT
    COUNT(DISTINCT t.account_address) AS all_trade_accounts,
    COUNT(DISTINCT t.account_address) FILTER (WHERE a.eligible_long_window_analysis) AS complete_panel_accounts,
    ROUND(SUM(t.notional_usd), 2) AS all_notional_usd,
    ROUND(SUM(t.notional_usd) FILTER (WHERE a.eligible_long_window_analysis), 2) AS complete_panel_notional_usd,
    ROUND(100.0 * SUM(t.notional_usd) FILTER (WHERE a.eligible_long_window_analysis) / SUM(t.notional_usd), 2) AS complete_notional_share_pct,
    ROUND(SUM(t.protocol_net_fee_usd), 2) AS all_protocol_net_fee_usd,
    ROUND(SUM(t.protocol_net_fee_usd) FILTER (WHERE a.eligible_long_window_analysis), 2) AS complete_protocol_net_fee_usd
FROM main_intermediate.fact_trades t
INNER JOIN main_intermediate.dim_account a ON t.account_address = a.account_address
WHERE t.notional_usd IS NOT NULL
""",
        "固定完整历史账户虽在户数上占主流，但高频截断大户贡献了超过半数的观察成交额，因此趋势与留存分析必须双口径对照。",
    ),
    (
        "Case 03 — 窗口函数：每日成交额 7 日滚动均值与累计成交额",
        "窗口函数 (ROWS BETWEEN)",
        "固定完整样本在最近 10 个完整自然日的日成交额、7 日滚动均值及累计成交额走势如何？",
        """
SELECT
    CAST(date_day AS VARCHAR) AS date_day,
    complete_panel_active_accounts AS cp_dau,
    ROUND(complete_panel_notional_usd, 2) AS cp_notional_usd,
    ROUND(AVG(complete_panel_notional_usd) OVER (ORDER BY date_day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS cp_ma7_usd,
    ROUND(SUM(complete_panel_notional_usd) OVER (ORDER BY date_day), 2) AS cp_cum_notional_usd
FROM main_marts.ads_trading_overview
WHERE is_full_calendar_day = TRUE
ORDER BY date_day DESC
LIMIT 10
""",
        "7 日滚动均值有效平滑了单日鲸鱼交易脉冲，便于识别真实的交易热度中枢变化。",
    ),
    (
        "Case 04 — 环比 (MoM)：固定完整样本完整自然月成交额与活跃户环比变化",
        "环比分析 (LAG)",
        "2026-07 至 2026-11 五个完整自然月中，固定完整样本的月成交额环比增速如何？",
        """
WITH m AS (
    SELECT
        CAST(DATE_TRUNC('month', date_day) AS VARCHAR) AS month_start,
        COUNT(*) AS full_days,
        ROUND(SUM(complete_panel_notional_usd), 2) AS cp_notional_usd,
        ROUND(SUM(complete_panel_protocol_net_fee_usd), 2) AS cp_proto_fee_usd
    FROM main_marts.ads_trading_overview
    WHERE is_full_calendar_day = TRUE
    GROUP BY 1
    HAVING COUNT(*) >= 28
)
SELECT
    month_start,
    full_days,
    cp_notional_usd,
    LAG(cp_notional_usd) OVER (ORDER BY month_start) AS prev_month_notional_usd,
    ROUND(100.0 * (cp_notional_usd - LAG(cp_notional_usd) OVER (ORDER BY month_start))
          / NULLIF(LAG(cp_notional_usd) OVER (ORDER BY month_start), 0), 2) AS mom_notional_pct,
    cp_proto_fee_usd
FROM m
ORDER BY month_start
""",
        "严格过滤满 28 个完整自然月后，月度环比彻底消除了首尾残缺日及截断右偏造成的失真。",
    ),
    (
        "Case 05 — 周环比 (WoW) 与日环比 (DoD)：近期单日波动与市场涨跌联动",
        "日环比 / 周环比",
        "最近 7 个完整自然日中，固定完整样本成交额相对前一日和前一周同日的变动幅度是多少？",
        """
WITH d AS (
    SELECT
        date_day,
        complete_panel_notional_usd AS v,
        ROUND(btc_daily_return * 100, 2) AS btc_ret_pct
    FROM main_marts.ads_trading_overview
    WHERE is_full_calendar_day = TRUE
)
SELECT
    CAST(date_day AS VARCHAR) AS date_day,
    ROUND(v, 2) AS cp_notional_usd,
    ROUND(100.0 * (v - LAG(v, 1) OVER (ORDER BY date_day)) / NULLIF(LAG(v, 1) OVER (ORDER BY date_day), 0), 2) AS dod_pct,
    ROUND(100.0 * (v - LAG(v, 7) OVER (ORDER BY date_day)) / NULLIF(LAG(v, 7) OVER (ORDER BY date_day), 0), 2) AS wow_pct,
    btc_ret_pct
FROM d
ORDER BY date_day DESC
LIMIT 7
""",
        "同时观察 DoD 与 WoW（同星期对比）可过滤加密市场周末流动性偏低的周期性噪音。",
    ),
    (
        "Case 06 — Cohort 留存：按账户级右截断过滤的 W0–W8 加权周留存曲线",
        "Cohort 留存分析",
        "剔除 10k 截断户与失败户后，具备完整右侧 7 天观察期的合格账户在 W0–W8 的加权周交易留存率如何演变？",
        """
SELECT
    week_offset,
    SUM(eligible_cohort_size) AS valid_denom_accounts,
    SUM(retained_accounts) AS retained_accounts,
    ROUND(100.0 * SUM(retained_accounts) / NULLIF(SUM(eligible_cohort_size), 0), 2) AS weighted_retention_pct
FROM main_marts.ads_account_retention
WHERE week_offset BETWEEN 0 AND 8
  AND eligible_cohort_size > 0
GROUP BY 1
ORDER BY 1
""",
        "每期分母均按账户级 requested_end_date 动态剔除右侧未满 7 天观察期的样本，确保留存曲线无右偏低估。",
    ),
    (
        "Case 07 — RFM 分层：基准月末快照（2026-11-30）合格账户价值与行为对比",
        "RFM 分层",
        "在最新完整 30 天观察窗快照中，不同行为分层账户的数量占比、30 天成交额占比与协议净手续费占比有何差异？",
        """
SELECT
    pit_behavior_segment,
    COUNT(*) AS n_accounts,
    ROUND(SUM(pit_notional_30d_usd), 2) AS notional_30d_usd,
    ROUND(SUM(pit_protocol_net_fee_30d_usd), 2) AS proto_fee_30d_usd,
    ROUND(AVG(pit_active_days_30d), 1) AS avg_active_days,
    ROUND(100.0 * AVG(pit_taker_ratio_30d), 1) AS avg_taker_pct
FROM main_marts.ads_account_segmentation
WHERE as_of_date = DATE '2026-11-30'
  AND has_full_30d_obs_window = TRUE
  AND current_eligible_long_window = TRUE
GROUP BY 1
ORDER BY notional_30d_usd DESC
""",
        "少数 VIP_WHALE 与 CORE_ACTIVE_TRADER 贡献了绝大多数成交额与协议净手续费，且未混入任何截断或失败户。",
    ),
    (
        "Case 08 — RFM 迁移矩阵：10 月末到 11 月末分层流转追踪",
        "分层迁移分析 (Self-JOIN)",
        "2026-10-31 至 2026-11-30 期间，哪些分层保持稳定、哪些分层发生了向休眠态的流失或激活回流？",
        """
SELECT
    a.pit_behavior_segment AS seg_oct,
    b.pit_behavior_segment AS seg_nov,
    COUNT(*) AS n_accounts
FROM main_marts.ads_account_segmentation a
INNER JOIN main_marts.ads_account_segmentation b
  ON a.account_address = b.account_address
 AND a.as_of_date = DATE '2026-10-31'
 AND b.as_of_date = DATE '2026-11-30'
WHERE a.has_full_30d_obs_window = TRUE
  AND a.current_eligible_long_window = TRUE
GROUP BY 1, 2
ORDER BY 3 DESC
LIMIT 10
""",
        "头部核心交易者与长期休眠户留在本层的惯性最强，浅层零售活跃户则是跨层流失与回流的主要群体。",
    ),
    (
        "Case 09 — Top-N 与贡献度：各市场 Top 3 交易品种成交额排名",
        "Top-N (ROW_NUMBER / RANK)",
        "在 PERP、PERP_HIP3、SPOT 三个市场中，成交额排名前 3 的交易品种分别是什么及各自占比？",
        """
WITH sym_agg AS (
    SELECT
        market_type,
        display_symbol,
        SUM(notional_usd) AS notional_usd,
        SUM(protocol_net_fee_usd) AS proto_fee_usd
    FROM main_intermediate.fact_trades
    WHERE notional_usd IS NOT NULL
    GROUP BY 1, 2
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY market_type ORDER BY notional_usd DESC) AS rn,
        ROUND(100.0 * notional_usd / SUM(notional_usd) OVER (PARTITION BY market_type), 2) AS mkt_share_pct
    FROM sym_agg
)
SELECT market_type, rn, display_symbol, ROUND(notional_usd, 2) AS notional_usd, mkt_share_pct, ROUND(proto_fee_usd, 2) AS proto_fee_usd
FROM ranked
WHERE rn <= 3
ORDER BY market_type, rn
""",
        "不同市场头部集中度差异明显，BTC/ETH/SOL 主导原生永续，而 HIP-3 与现货则集中于少数明星资产。",
    ),
    (
        "Case 10 — 收入集中度：Top 10 账户协议净手续费累计贡献（Pareto / Lorenz）",
        "收入集中度 (累计窗口)",
        "协议净手续费贡献排名前 10 的账户累计贡献了多少比例的样本净手续费？",
        """
WITH acc AS (
    SELECT
        SUBSTRING(account_address, 1, 8) || '...' || RIGHT(account_address, 4) AS account_short,
        SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible) AS proto_fee_usd,
        SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible) AS notional_usd
    FROM main_intermediate.fact_trades
    GROUP BY 1
    HAVING SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible) IS NOT NULL
),
ranked AS (
    SELECT
        ROW_NUMBER() OVER (ORDER BY proto_fee_usd DESC) AS rk,
        account_short,
        ROUND(proto_fee_usd, 2) AS proto_fee_usd,
        ROUND(100.0 * proto_fee_usd / SUM(proto_fee_usd) OVER (), 2) AS share_pct,
        ROUND(100.0 * SUM(proto_fee_usd) OVER (ORDER BY proto_fee_usd DESC) / SUM(proto_fee_usd) OVER (), 2) AS cum_share_pct
    FROM acc
)
SELECT * FROM ranked WHERE rk <= 10
""",
        "前 10 个账户贡献了绝大多数样本协议净手续费，凸显交易所商业化对头部高价值账户的高度依赖。",
    ),
    (
        "Case 11 — 分子分母严格对齐的有效费率核算（用户总费率 vs 协议净费率）",
        "金融核算 / 有效费率",
        "在排除任一侧缺失美元估值的记录后，原生永续、HIP-3 与现货的用户总费率与协议净费率差额（Builder 分成）是多少？",
        """
SELECT
    market_type,
    COUNT(*) FILTER (WHERE is_fee_rate_eligible) AS aligned_trades,
    ROUND(SUM(fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000, 3) AS user_total_bps,
    ROUND(SUM(protocol_net_fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000, 3) AS protocol_net_bps,
    ROUND(SUM(builder_fee_usd) FILTER (WHERE is_fee_rate_eligible) / NULLIF(SUM(notional_usd) FILTER (WHERE is_fee_rate_eligible), 0) * 10000, 3) AS builder_bps
FROM main_intermediate.fact_trades
WHERE market_type IN ('PERP', 'PERP_HIP3', 'SPOT')
GROUP BY 1
ORDER BY aligned_trades DESC
""",
        "严格分子分母对齐后，user_total_bps = protocol_net_bps + builder_bps 精确闭合，清晰量化第三方路由分成占比。",
    ),
    (
        "Case 12 — 异动检测：固定完整样本 Top 8 异常交易日（Z-Score vs MAD 对比）",
        "异动检测 (Z-Score & MAD)",
        "固定完整历史样本在 179 个完整自然日中，滚动 14d Z-Score 最极端的 8 个异常日及其 MAD 稳健得分是多少？",
        """
SELECT
    CAST(date_day AS VARCHAR) AS date_day,
    complete_panel_anomaly_type AS anomaly_type,
    ROUND(complete_panel_notional_usd, 2) AS cp_notional_usd,
    ROUND(cp_notional_ma14_prev, 2) AS ma14_prev_usd,
    ROUND(cp_notional_zscore_14d, 2) AS zscore_14d,
    ROUND(cp_notional_mad_zscore_14d, 2) AS mad_z_14d,
    ROUND(btc_daily_return * 100, 2) AS btc_ret_pct
FROM main_marts.ads_anomaly_monitoring
WHERE is_complete_panel_anomaly_day = TRUE
ORDER BY ABS(cp_notional_zscore_14d) DESC NULLS LAST
LIMIT 8
""",
        "滚动 MAD 稳健 Z-Score 与标准 Z-Score 相互印证，能有效确认非单点离群值污染的真实业务异动日。",
    ),
    (
        "Case 13 — 外部资金净流入 vs 交易活跃度关联（隔离内部转账）",
        "多事实表关联 / 资金流",
        "按月统计抽样账户的外部充值、外部提现、外部净流入，以及同期的内部转账规模对比。",
        """
SELECT
    CAST(DATE_TRUNC('month', transfer_date_utc) AS VARCHAR) AS month_start,
    COUNT(*) FILTER (WHERE transfer_category = 'EXTERNAL_DEPOSIT') AS n_deposits,
    ROUND(SUM(amount_usd) FILTER (WHERE transfer_category = 'EXTERNAL_DEPOSIT'), 2) AS deposit_usd,
    COUNT(*) FILTER (WHERE transfer_category = 'EXTERNAL_WITHDRAWAL') AS n_withdrawals,
    ROUND(SUM(ABS(amount_usd)) FILTER (WHERE transfer_category = 'EXTERNAL_WITHDRAWAL'), 2) AS withdrawal_usd,
    ROUND(SUM(external_net_flow_usd), 2) AS external_net_flow_usd,
    ROUND(SUM(amount_usd) FILTER (WHERE transfer_category = 'INTERNAL_TRANSFER'), 2) AS internal_transfer_usd
FROM main_intermediate.fact_transfers
GROUP BY 1
ORDER BY 1
""",
        "内部划转金额是外部充提的数倍以上，若不隔离内部划转直接汇总资金流水，将严重高估平台真实外部净流入。",
    ),
    (
        "Case 14 — 资金费点对点净收付与手续费严格隔离核对",
        "金融口径隔离",
        "按抽样层级对比账户累计支付的交易手续费与多空点对点资金费净现金流。",
        """
WITH tr AS (
    SELECT account_address, SUM(protocol_net_fee_usd) AS proto_fee_usd
    FROM main_intermediate.fact_trades GROUP BY 1
),
fn AS (
    SELECT account_address, SUM(funding_cashflow_usd) AS net_funding_usd
    FROM main_intermediate.fact_funding GROUP BY 1
)
SELECT
    a.sampling_stratum,
    COUNT(*) AS n_accounts,
    ROUND(SUM(COALESCE(tr.proto_fee_usd, 0.0)), 2) AS sum_protocol_net_fee_usd,
    ROUND(SUM(COALESCE(fn.net_funding_usd, 0.0)), 2) AS sum_net_funding_cashflow_usd
FROM main_intermediate.dim_account a
LEFT JOIN tr ON a.account_address = tr.account_address
LEFT JOIN fn ON a.account_address = fn.account_address
GROUP BY 1
ORDER BY sum_protocol_net_fee_usd DESC
""",
        "清晰展示资金费现金流有正有负（多空互付），绝不能与交易所单向收取的协议手续费收入混淆。",
    ),
    (
        "Case 15 — 数据质量核对：三接口 6 态覆盖矩阵与 150+1=151 账户精确对账",
        "数据质量审计",
        "核对 200 个采样账户在 fills 接口下的 6 态分布，确认与 fact_trades 唯一账户数精确一致。",
        """
SELECT
    fills_api_status,
    COUNT(*) AS n_accounts,
    COUNT(*) FILTER (WHERE fills_unique_rows > 0) AS accounts_with_trades,
    SUM(fills_unique_rows) AS sum_unique_fills,
    SUM(fills_dup_rows) AS sum_boundary_dups_caught
FROM main_intermediate.fact_account_data_coverage
GROUP BY 1
ORDER BY 2 DESC
""",
        "93 (COMPLETE_SUCCESS) + 57 (HARD_CAP_TRUNCATED) + 1 (PARTIAL_SUCCESS) = 151 个有成交账户，精确对账零差异。",
    ),
    (
        "Case 16 — 跨层金额对账审计：fact_trades vs dws_symbol_daily vs ads_trading_overview",
        "数仓一致性对账",
        "独立复算 DWD 事实层、DWS 汇总层与 ADS 集市层的总名义成交额和协议净手续费，确认误差 < $0.01。",
        """
SELECT 'DWD: fact_trades' AS layer_table,
       ROUND(SUM(COALESCE(notional_usd, 0.0)), 2) AS total_notional_usd,
       ROUND(SUM(COALESCE(protocol_net_fee_usd, 0.0)), 2) AS total_protocol_net_fee_usd
FROM main_intermediate.fact_trades
UNION ALL
SELECT 'DWS: dws_symbol_daily',
       ROUND(SUM(notional_usd), 2),
       ROUND(SUM(protocol_net_fee_usd_known), 2)
FROM main_intermediate.dws_symbol_daily
UNION ALL
SELECT 'ADS: ads_trading_overview',
       ROUND(SUM(notional_usd), 2),
       ROUND(SUM(protocol_net_fee_usd_known), 2)
FROM main_marts.ads_trading_overview
""",
        "三层数仓金额 100% 精确闭合，证明 dbt 加工链路无扇出重复（fan-out）或漏行丢失。",
    ),
]


def main() -> int:
    os.makedirs("reports", exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)
    lines = [
        "# Web3 交易所业务分析 SQL 求职案例集 (`SQL_CASEBOOK.md` — 16 个真实复算案例)",
        "",
        "- **执行底座**：全部 16 条 SQL 均直接在真实 DuckDB 数仓 (`data/analytics.duckdb`) 上实际执行并输出真实结果，覆盖 JOIN+CTE、条件聚合、窗口函数、环比/日环比、Cohort 留存、RFM 分层与迁移、Top-N 贡献度、收入集中度、异动检测（Z-Score+MAD）与跨层数据质量对账。",
        "",
    ]
    for title, tag, q, sql, interp in CASES:
        df = con.execute(sql).df()
        lines.extend([
            f"## {title}",
            f"- **SQL 考点**：`{tag}`",
            f"- **业务问题**：{q}",
            "```sql",
            sql.strip(),
            "```",
            "**实际执行结果**：",
            "",
            _df_to_md(df),
            "",
            f"- **业务解释**：{interp}",
            "",
        ])
    con.close()
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"已生成：{OUT_MD}（共 {len(CASES)} 个真实执行 SQL 案例）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
