# Metabase 业务看板设计、核验 SQL 与复现指南 (`DASHBOARD_GUIDE.md`)

> **字段与口径 100% 实测核验**：本指南与 `bi/metabase_queries.sql` 中全部 **20 条 SQL 查询**均已通过自动化单元测试（`tests/test_phase2_invariants.py` + `tests/test_fee_rate_consistency.py`，**13/13 PASS**）在真实数仓 `main_marts.*` 上逐条执行验证（**0 字段缺失、0 语法错误**）。所有跨日期/市场/分层有效手续费率（bps）均严格采用 **同集 `is_fee_rate_eligible` 分子分母汇总比值**（`SUM(fee_rate_eligible_protocol_net_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0`），分母为 0 返回 `NULL`，**绝不对日费率直接求平均**。

---

## 一、PostgreSQL 16.16 实库同步与 Metabase 部署状态

- **PostgreSQL 16.16 实库同步（6/6 PASS）**：
  - 实测版本：`PostgreSQL 16.16 (Homebrew) on aarch64-apple-darwin25.6.0`（`127.0.0.1:5432`，数据库 `exchange_analytics`，schema `marts`）
  - 执行 `.venv/bin/python src/bi/sync_marts_to_postgres.py` 返回 **`LIVE_POSTGRES16_SYNC_AND_IDEMPOTENCY_PASSED | 幂等性验证：True`**，6 张 ADS 集市表与 DuckDB 行数、列数、关键金额汇总与 NULL 保留数 100% 一致（脱敏校验日志：`reports/logs/pg_sync_verification.json`）。
- **Metabase OSS 本地运行**：
  - 已通过 Homebrew `openjdk`（Java 21+）运行 `/tmp/metabase.jar`（`http://localhost:3000`），数据源 `Hyperliquid Exchange Analytics` 状态 **`● Connected`**。
  - 已提交实时直连 PostgreSQL 16 的截图样本：`reports/figures/metabase_01_executive_overview.png`、`reports/figures/metabase_02_trading_performance.png`（详见第 3 节 5 张完整交互式看板截图清单与参数配置）。

---

## 二、5 个交互式 Dashboard 规范、核验 SQL 与联动筛选器参数配置

> **筛选器设计原则**：仅配置底层 `marts.*` 表真实存在且能正确联动的筛选器，绝不添加装饰性无效筛选器。在 Metabase SQL 编辑器中，只需在 `WHERE` 子句追加 `[[AND {{filter_name}}]]` 并在右侧 **Variables** 面板选择 **Field Filter** 绑定下表字段即可实现多卡片实时联动。

| Dashboard | 底层集市表 | 实际支持的联动筛选器（Field Filter 绑定列） | 对应 SQL 编号 (`bi/metabase_queries.sql`) |
| --- | --- | --- | --- |
| **1. Executive Overview** | `marts.ads_trading_overview` | `date_range` → `ads_trading_overview.date_day` | `D1-Q1` ～ `D1-Q4` |
| **2. Trading Performance** | `marts.ads_trading_overview`、`marts.ads_fee_analysis` | `date_range` → `date_day`；`market_type` → `ads_fee_analysis.market_type` | `D2-Q1` ～ `D2-Q4` |
| **3. Retention & Account Segmentation** | `marts.ads_account_retention`、`marts.ads_account_segmentation` | `snapshot_date` → `ads_account_segmentation.as_of_date`；`sampling_stratum` → `ads_account_segmentation.current_sampling_stratum` | `D3-Q1` ～ `D3-Q4` |
| **4. Fee & Monetization** | `marts.ads_fee_analysis` | `date_range` → `ads_fee_analysis.date_day`；`market_type` → `ads_fee_analysis.market_type`；`sampling_stratum` → `ads_fee_analysis.sampling_stratum` | `D4-Q1` ～ `D4-Q4` |
| **5. Anomaly Monitoring & Data Quality** | `marts.ads_anomaly_monitoring`、`marts.ads_data_quality` | `date_range` → `ads_anomaly_monitoring.date_day`；`anomaly_class` → `ads_anomaly_monitoring.anomaly_panel_classification`；`sampling_stratum` → `ads_data_quality.sampling_stratum` | `D5-Q1` ～ `D5-Q4` |

### Dashboard 1 — Executive Overview（经营总览）
- **核心卡片**：(1) 全样本 vs 固定完整样本累计已验证成交额与协议净费；(2) 双口径日成交额趋势（Line）；(3) 日协议净手续费与对齐有效费率（Combo）；(4) 日活跃交易地址数与外部资金净流入 `external_net_flow_usd`（Line）。
- **示例核验 SQL (`D1-Q4`)**：
  ```sql
  SELECT date_day,
         active_trading_accounts,
         complete_panel_active_accounts,
         ROUND(CAST(external_net_flow_usd AS NUMERIC) / 1e6, 2) AS external_net_flow_m
  FROM marts.ads_trading_overview
  WHERE is_full_calendar_day = true
    [[AND {{date_range}}]]
  ORDER BY date_day;
  ```

### Dashboard 2 — Trading Performance（交易经营分析）
- **核心卡片**：(1) 完整自然月（`>=28` 天）全样本 vs 固定完整样本成交额对照（Bar）；(2) 分市场成交额 `fee_rate_eligible_notional_usd` 与有效笔数 `fee_rate_eligible_trades`（Bar）；(3) 日 Maker vs Taker 成交额趋势（Area）；(4) 固定完整样本月均活跃户数与平均单笔成交额（Table，完整 LMDI 三因子拆解见 `TRADING_PERFORMANCE_REPORT.md` 与 `monthly_performance_review_2026-11.md`）。
- **示例核验 SQL (`D2-Q2`)**：
  ```sql
  SELECT market_type,
         ROUND(CAST(SUM(fee_rate_eligible_notional_usd) AS NUMERIC) / 1e6, 2) AS eligible_notional_m,
         SUM(fee_rate_eligible_trades) AS eligible_trades
  FROM marts.ads_fee_analysis
  WHERE 1=1
    [[AND {{date_range}}]]
    [[AND {{market_type}}]]
  GROUP BY 1
  ORDER BY 2 DESC;
  ```

### Dashboard 3 — Retention & Account Segmentation（留存与账户分层）
- **核心卡片**：(1) W0–W12 加权周度 Cohort 留存衰减曲线（Line，分母按最后完整观察自然日 `2026-12-02` 校准）；(2) 周度 Cohort 留存热力表（Table）；(3) `2026-11-30` PIT 30 天 RFM 价值贡献（Bar，`N=125` 完整合格池）；(4) 多月 PIT 分层结构演变（Stacked Bar）。

### Dashboard 4 — Fee & Monetization（手续费与变现效率）
- **核心卡片**：(1) 分市场用户总费 / 协议净费 / Builder Fee / Maker 返佣与分子分母一致有效费率（Bar/Table）；(2) 剔除 HIP-3 敏感性对照（Table，`2.441 bps → 2.955 bps`）；(3) 分抽样分层费用贡献（Bar）；(4) 月度协议净费 vs Builder Fee 与月度汇总净费率趋势（Combo）。
- **示例核验 SQL (`D4-Q1`，分子分母严格一致汇总比值)**：
  ```sql
  SELECT market_type,
         ROUND(CAST(SUM(user_total_fee_usd_known) AS NUMERIC), 2) AS user_total_fee_usd,
         ROUND(CAST(SUM(protocol_net_fee_usd_known) AS NUMERIC), 2) AS protocol_net_fee_usd,
         ROUND(CAST(SUM(builder_fee_usd) AS NUMERIC), 2) AS builder_fee_usd,
         ROUND(CAST(SUM(maker_rebate_usd) AS NUMERIC), 2) AS maker_rebate_usd,
         ROUND(CAST(SUM(user_total_fee_usd_known) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_user_bps,
         ROUND(CAST(SUM(protocol_net_fee_usd_known) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0 AS NUMERIC), 3) AS eff_proto_net_bps
  FROM marts.ads_fee_analysis
  WHERE 1=1
    [[AND {{date_range}}]]
    [[AND {{market_type}}]]
    [[AND {{sampling_stratum}}]]
  GROUP BY 1
  ORDER BY 3 DESC;
  ```

### Dashboard 5 — Anomaly Monitoring & Data Quality（异动监控与数据质量）
- **核心卡片**：(1) 固定完整样本 14 自然日滚动 Z-Score vs MAD 监控（Line）；(2) 异常面板分类统计（`CONFIRMED_BOTH_PANELS` vs `COVERAGE_SENSITIVE_ANOMALY`）；(3) 异常日下钻表（含稠密日序列 `top_delta_display_symbol` 与增量变动额）；(4) 六态接口采集与估值覆盖率监控表（`ads_data_quality`：`accounts_sampled`、`fills_complete_success`、`fills_hard_cap_truncated`、`fills_partial_success`、`fills_api_failed`、`fills_no_activity_180d`、`truncated_pct`、`notional_usd_valuation_coverage_pct`、`fee_usd_valuation_coverage_pct`）。

---

## 三、完整 20 条 SQL 复现文件与 20 张真实 Metabase 运行截图归档
- **完整可执行 SQL 文件**：`exchange-business-analytics/bi/metabase_queries.sql`（20 条 SQL 均已在自动化单测与本地 Metabase + PostgreSQL 16.16 中实跑通过）。
- **20 张真实直连 PostgreSQL 16 的 Metabase 运行截图（已全部归档至 `exchange-business-analytics/reports/figures/`）**：
  - **Dashboard 1 — Executive Overview**：`卡片 1-1：总成交额与协议净费对照.png`、`卡片 1-2：双口径日成交额趋势.png`、`卡片 1-3：日协议净手续费与有效费率.png`、`卡片 1-4：日活跃交易账户数与外部资金净流入.png`
  - **Dashboard 2 — Trading Performance**：`卡片 2-1：完整自然月成交额对照.png`、`卡片 2-2：分市场成交额与有效成交笔数.png`、`卡片 2-3：日 Maker vs Taker 成交额趋势.png`、`卡片 2-4：固定完整样本月度活跃与单笔均额.png`
  - **Dashboard 3 — Retention & Account Segmentation**：`卡片 3-1：W0–W12 加权周度 Cohort 留存衰减曲线.png`、`卡片 3-2：周度 Cohort 留存矩阵.png`、`卡片 3-3：PIT 30 天 RFM 价值贡献.png`、`卡片 3-4：月度 PIT 账户分层演变.png`
  - **Dashboard 4 — Fee & Monetization**：`卡片 4-1：分市场费用拆分与对齐有效费率.png`、`卡片 4-2：剔除 HIP-3 敏感性对照.png`、`卡片 4-3：分抽样层级手续费贡献与净费率.png`、`卡片 4-4：月度协议净费 vs Builder Fee 与净费率趋势.png`
  - **Dashboard 5 — Anomaly Monitoring & Data Quality**：`卡片 5-1：固定完整样本 14 自然日滚动 Z-Score vs MAD.png`、`卡片 5-2：异常日双面板分类汇总.png`、`卡片 5-3：真实异常与覆盖敏感异常日下钻表.png`、`卡片 5-4：按抽样分层六态接口覆盖与估值质量监控.png`
