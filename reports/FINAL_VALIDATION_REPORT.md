# Exchange Business Analytics — Phase 4 Final Validation Report (`FINAL_VALIDATION_REPORT.md`)

- **分支**：`feature/exchange-business-analytics`
- **基线 Commit**：`ebbbbd8ff05d6d6ccc2e3a38038f970825ddbaa2`（Phase 3 验收基线）
- **最终冻结原则**：不重新采集全量 200 户数据、不修改量化研究（`perp-funding-factors`）与 AML（`exchange-kyt-aml`、`workbench`）模块、不新增机器学习模型、不引入 Airflow 等额外技术栈。

---

## 1. Phase 4 口径修正核验清单（9/9 完成）

| 修正项 | 落地位置 | 核验状态与实测结果 |
| --- | --- | --- |
| 1. 将 11 个仅全样本触发日期标为 `coverage-sensitive anomalies` | `ads_anomaly_monitoring.sql`、`analyze_anomalies.py`、`ANOMALY_ATTRIBUTION_REPORT.md` | **PASS** — 新增 `is_coverage_sensitive_anomaly` 与 `anomaly_panel_classification` |
| 2. 逐日核实 11 个覆盖敏感异常日的截断户覆盖变化与真实异动可能 | `ANOMALY_ATTRIBUTION_REPORT.md` 第 2 节 | **PASS** — 逐日查明：`1` 天 `LIKELY_COVERAGE_SHIFT`、`3` 天 `MIXED_COVERAGE_AND_MARKET`、`7` 天 `TRUNCATED_WHALE_EVENT_NEEDS_REVIEW` |
| 3. 留存有效分母改用账户最后一个完整观察自然日（`2026-12-02`） | `ads_account_retention.sql`、`analyze_retention.py` | **PASS** — D1 `56.52% (52/92)`、D7 滚动 `85.56% (77/90)`、D30 第 4 周 `67.07% (55/82)` |
| 4. 统一首次成交后 7 个自然日行为观察窗 + 样本量与 Wilson 95% CI | `analyze_retention.py`、`RETENTION_ANALYSIS_REPORT.md` | **PASS** — 低/中/高频组（`n=7/17/58`）均附完整 W1/W4 点估计与 Wilson 95% CI |
| 5. 明确观察性分析不能证明频次提升导致留存提高 | `RETENTION_ANALYSIS_REPORT.md`、`BUSINESS_ANALYSIS_REPORT.md`、`INTERVIEW_GUIDE.md` | **PASS** — 全文清除因果断言并披露自选择偏差与混杂因素 |
| 6. 修正 30 天 RFM 闭区间 `[as_of_date-29d, as_of_date]` 起止与完整性 | `ads_account_segmentation.sql`、`analyze_segmentation.py` | **PASS** — 显式输出 `rfm_window_start_date` / `rfm_window_end_date` 且要求全部 30 天落在 `[2026-06-07, 2026-12-02]` 内 |
| 7. 交易对异动基线改用前 14 自然日窗口（非连续 14 条记录） | `ads_anomaly_monitoring.sql`（`RANGE BETWEEN INTERVAL 14 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING`）、`analyze_anomalies.py` | **PASS** — 消除稀疏交易对非连续记录高估基线问题 |
| 8. HIP-3 报价核实与剔除 HIP-3 敏感性分析 | `FEE_ANALYTICS_REPORT.md` 第 1.1 节、`BUSINESS_ANALYSIS_REPORT.md` | **PASS** — 保留 `HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN` 标记；剔除 HIP-3 后对齐成交额 `$2,850.95M`、协议净费 `$842,318.84`（`93.9%`）、净费率 `2.955 bps`（`+0.514 bps`） |
| 9. 全报告口径一致性与非因果措辞审查 | 全部 8 份报告 + 自动化报表 + 简历摘要 | **PASS** — 所有核心数值与 DuckDB 集市层 100% 一致 |

---

## 2. dbt Core、本模块单测与项目一 30 项回归测试证据

| 测试套件 | 执行命令 | 实测结果 | 独立证据 / 日志路径 |
| --- | --- | --- | --- |
| **dbt build** | `.venv/bin/python src/warehouse/run_dbt.py --save-results dbt_project/target/build_run_results.json --log-file reports/logs/dbt_build.log -- build --profiles-dir dbt_project --project-dir dbt_project --threads 1` | **PASS=105 WARN=0 ERROR=0**（25 模型 + 80 测试，10.38s） | `dbt_project/target/build_run_results.json`、`reports/logs/dbt_build.log` |
| **dbt test** | `.venv/bin/python src/warehouse/run_dbt.py --save-results dbt_project/target/test_run_results.json --log-file reports/logs/dbt_test.log -- test --profiles-dir dbt_project --project-dir dbt_project --threads 1` | **PASS=80 WARN=0 ERROR=0**（3.56s） | `dbt_project/target/test_run_results.json`、`reports/logs/dbt_test.log` |
| **本模块工程与 Final Freeze 不变式单测** | `.venv/bin/pytest -v tests/test_phase2_invariants.py` | **8/8 PASSED**（含六态分类、故障恢复、增量幂等、数仓 NULL 与休眠不变式、Phase 4 口径、自动化报表、**20 条 Metabase SQL 逐条执行**及 **LMDI 专项/月报精确到分一致**验证） | `reports/logs/pytest_final_freeze.log` |
| **项目一 30 项原有回归测试** | 在原生 macOS 终端（`(python)` Python 3.11.8 + `duckdb 2.0.1`）分目录执行 3 个子项目 `pytest -v` | **30/30 PASSED**（`exchange-kyt-aml`: 9 passed / 0.56s；`workbench`: 7 passed / 0.42s；`perp-funding-factors`: 14 passed / 1.99s） | `reports/logs/project1_regression_30tests.log` |

---

## 3. PostgreSQL 16 真实同步与 Metabase 看板验收结果

- **PostgreSQL 16.16 真实同步与两次幂等核对（6/6 PASS）**：
  - 实测版本：`PostgreSQL 16.16 (Homebrew) on aarch64-apple-darwin25.6.0`（目标库：`exchange_analytics`，schema：`marts`）
  - 执行 `src/bi/sync_marts_to_postgres.py` 返回 **`LIVE_POSTGRES16_SYNC_AND_IDEMPOTENCY_PASSED | 幂等性验证：True`**（完整核对记录见 `data/bi_export/pg_sync_verification.json`）：

| ADS 集市表 (`marts.*`) | DuckDB / PG16 行数 | 列数 | 核心校验金额列（DuckDB = PG16） | NULL 保留数（DuckDB = PG16） | 两次幂等同步 |
| --- | --- | --- | --- | --- | --- |
| `ads_trading_overview` | `181 / 181` | `40` | `notional_usd = 3,677,292,296.3456` | `0 / 0` | **PASS** |
| `ads_account_retention` | `322 / 322` | `10` | `eligible_cohort_size = 1,844.0` | `22 / 22` | **PASS** |
| `ads_account_segmentation` | `1,400 / 1,400` | `22` | `pit_notional_30d_usd = 4,676,297,190.5874` | `622 / 622` | **PASS** |
| `ads_fee_analysis` | `1,956 / 1,956` | `22` | `protocol_net_fee_usd_known = 897,516.6118` | `153 / 153` | **PASS** |
| `ads_anomaly_monitoring` | `179 / 179` | `34` | `notional_usd = 3,471,721,457.3175` | `7 / 7` | **PASS** |
| `ads_data_quality` | `5 / 5` | `27` | `total_notional_usd = 3,677,292,296.3456` | `0 / 0` | **PASS** |

- **Metabase 看板真实运行截图（20/20 卡片全部完成）**：已通过本机 Metabase OSS 直连 PostgreSQL 16.16（`Hyperliquid Exchange Analytics`），逐条运行 `bi/metabase_queries.sql` 全部 20 条查询并完成 20 张真实运行截图归档（`reports/figures/卡片 1-1：...png` ～ `卡片 5-4：...png`，覆盖全部 5 个业务看板主题，0 查询报错，数值与 DuckDB/PostgreSQL 一致）。

---

## 4. Phase 4 新增及更新交付物完整清单

- **口径修正数仓模型**：`dbt_project/models/marts/{ads_account_retention.sql, ads_account_segmentation.sql, ads_anomaly_monitoring.sql}`
- **自动化经营报表**：`src/reporting/generate_business_reports.py` + `reports/automated/{daily_trading_report_2026-11-14.md, weekly_business_review_2026-11-23.md, monthly_performance_review_2026-11.md}`
- **BI 同步与看板文档**：`src/bi/sync_marts_to_postgres.py`、`data/bi_export/*`、`reports/DASHBOARD_GUIDE.md`
- **校准后的分析报告与图表**：`reports/{BUSINESS_ANALYSIS_REPORT.md, TRADING_PERFORMANCE_REPORT.md, RETENTION_ANALYSIS_REPORT.md, ACCOUNT_SEGMENTATION_REPORT.md, FEE_ANALYTICS_REPORT.md, ANOMALY_ATTRIBUTION_REPORT.md, SQL_CASEBOOK.md}` + `reports/figures/p3_01_*.png` ～ `p3_05_*.png`
## 5. Fee Rate Consistency Hotfix（最终口径热修复验证）

- **修复根因**：此前 `ads_fee_analysis` 与 `ads_trading_overview` 仅在 CTE 内部聚合了 `fee_rate_eligible_total_fee_usd` 与 `fee_rate_eligible_protocol_net_fee_usd`，未在最终 `SELECT` 暴露，导致 Metabase `D4-Q1` ～ `D4-Q4` 使用了全量已估值手续费（`*_known`，含 19,479 笔 `OUTCOME_MARKET` 手续费 `$527.19`）除以仅含 `is_fee_rate_eligible = TRUE` 的成交额。
- **修复内容**：
  1. 在 `ads_fee_analysis.sql`（24 列）与 `ads_trading_overview.sql`（43 列）最终 `SELECT` 显式暴露 `fee_rate_eligible_*` 分子分母字段，并保留原有 `*_known` 字段含义不变。
  2. 更新 `bi/metabase_queries.sql`（`D4-Q1` ～ `D4-Q4`）及 `reports/DASHBOARD_GUIDE.md` 严格使用 `SUM(fee_rate_eligible_*_fee_usd) / NULLIF(SUM(fee_rate_eligible_notional_usd), 0) * 10000.0`。
  3. 新增 `tests/test_fee_rate_consistency.py`（5 项专项测试，与原 8 项合计 **13/13 PASSED**，日志见 `reports/logs/pytest_fee_hotfix.log`），验证全样本、分市场、分抽样层级、月度、含/剔除 HIP-3、零分母（`OUTCOME_MARKET -> NULL`）、未估值双侧剔除与 Maker 负手续费场景全部与 `fact_trades` 误差 **`0.0000 bps`**。
- **修复前后费率差异对照**（完整表见 `reports/logs/fee_rate_hotfix_comparison.md`）：
  - 全样本（含 HIP-3）：协议净费 `$897,516.61 → $896,989.42`（`-$527.19`），协议净费率 `2.4428 → 2.4414 bps`（`-0.0014 bps`）
  - 剔除 HIP-3：协议净费 `$842,846.02 → $842,318.84`（`-$527.19`），协议净费率 `2.9564 → 2.9545 bps`（`-0.0018 bps`）
  - 差异全部来自 `LOW_VOL`（`-$454.28`，`3.1281 → 3.1151 bps`）与 `HIGH_VOL`（`-$72.91`，`2.7437 → 2.7433 bps`），其余分层差异 `0.0000 bps`。
- **受影响 Metabase 卡片**：仅需在重新同步 PostgreSQL 16 后刷新并重截 `卡片 4-1` ～ `卡片 4-4`（共 4 张），其余 16 张不受影响。
