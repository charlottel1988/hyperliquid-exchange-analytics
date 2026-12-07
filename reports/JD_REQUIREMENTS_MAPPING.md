# Web3 Data Analyst / Analytics Engineer 招聘 JD 能力映射表 (`JD_REQUIREMENTS_MAPPING.md`)

本表将加密货币交易所及 Web3 协议团队常见 **Data Analyst / Trading Data Analyst / Analytics Engineer** 岗位招聘要求，逐项对应到本仓库中真实可核验的代码、数仓模型、测试证据与业务分析产出。

| 目标岗位核心 JD 要求 | 本项目落地实现与证据路径 | 量化可核验成果 |
| --- | --- | --- |
| **1. 熟悉链上/交易所 API 数据采集与工程稳定性（限流、退避、断点恢复、增量幂等）** | `src/ingest/`（加权限流、指数退避、断点恢复、分页去重、无进展终止、固定窗口接口级 watermark 增量更新）；`reports/DATA_SOURCE_AUDIT.md`、`reports/DATA_COLLECTION_REPORT.md` | 真实采集 200 户 180 天 `1,067,648` 条事实记录；`tests/test_phase2_invariants.py` 验证六态分类、三接口独立故障恢复、增量幂等、Metabase SQL 与 LMDI 一致性（**8/8 PASS**） |
| **2. 精通现代数据仓库分层建模（ODS / DWD / DWS / ADS）与 dbt Core 工程化实践** | `dbt_project/models/{staging,intermediate,marts}/`、`dbt_project/models/schema.yml`、`reports/WAREHOUSE_ARCHITECTURE.md`、`reports/DATA_DICTIONARY.md` | 构建 **25 个规范 dbt 模型**（**7 张 Staging**、**4 张 Fact 事实表**、**3 张 Dim 维度表**、**5 张 DWS 轻度汇总表**、**6 张 ADS 集市表**），`dbt build` **105/105 PASS**、`dbt test` **80/80 PASS** |
| **3. 具备严谨的数据质量治理意识（覆盖率、截断偏差、幸存者偏差、NULL 语义）** | `fact_account_data_coverage`、`ads_data_quality`、`reports/DATA_QUALITY_REPORT.md` | 显式区分 6 种接口采集状态；保留 `INACTIVE_30D` 对照层修正幸存者偏差；`API_FAILED` 严格保留 `NULL`；57 户 10k 截断户与失败户零误判为休眠 |
| **4. 精通复杂 SQL（CTE、窗口函数、环比、Cohort 留存、RFM、帕累托、异常检测）** | `reports/SQL_CASEBOOK.md`、`bi/metabase_queries.sql`、`src/analysis/build_sql_casebook.py` | 16 个直接在真实 DuckDB 上执行的业务 SQL 案例 + 20 条经自动化测试验证的 Metabase PostgreSQL 16 看板 SQL，覆盖 `RANGE` 自然日滑动窗口、稠密日期序列、LMDI 与分子分母对齐费率 |
| **5. 交易经营与指标拆解能力（从“指标涨了多少”深入到“为什么涨、谁驱动了变化”）** | `reports/TRADING_PERFORMANCE_REPORT.md`、`src/analysis/metrics_utils.py`、`reports/BUSINESS_ANALYSIS_REPORT.md` | 对比 All Observed vs Fixed Complete Panel；统一 LMDI 函数与有效成交笔数口径，实现专项报告与自动化月报 10→11 月拆解精确到分 100% 一致（误差 `$0.00`） |
| **6. 留存与用户分层分析能力（准确处理右截断、时间泄漏与统计置信区间）** | `reports/RETENTION_ANALYSIS_REPORT.md`、`reports/ACCOUNT_SEGMENTATION_REPORT.md` | 按最后完整观察自然日 `2026-12-02` 校准留存分母并附 Wilson 95% CI；严格区分 Cohort 首次观察成交日 ≠ 注册日；PIT RFM 严禁使用 `current_*` 未来特征 |
| **7. 金融/交易商业化核算能力（手续费、返佣、第三方分成、有效费率与敏感性分析）** | `reports/FEE_ANALYTICS_REPORT.md`、`dbt_project/models/intermediate/fact_trades.sql` | 实证验证 `fee` 包含 `builderFee` 并拆分协议净费（`fee - builderFee`）；分子分母同集对齐（`is_fee_rate_eligible`）；给出剔除 HIP-3 后的敏感性对照（`2.441 → 2.955 bps`） |
| **8. 业务异动监控与多维归因（Z-Score / MAD、覆盖敏感核查、真实增量贡献）** | `reports/ANOMALY_ATTRIBUTION_REPORT.md`、`dbt_project/models/marts/ads_anomaly_monitoring.sql` | 补齐无成交品种自然日稠密序列识别下降贡献；对 11 个 `coverage-sensitive anomalies` 逐日核查；3 个真实异常日按 `ΔV_i / ΔV_total` 完成 6 步归因 |
| **9. BI 看板设计与自动化经营报表落地（PostgreSQL 16 / Metabase / Daily-Weekly-Monthly）** | `reports/DASHBOARD_GUIDE.md`、`src/bi/sync_marts_to_postgres.py`、`src/reporting/generate_business_reports.py`、`reports/automated/` | 完成 PostgreSQL 16.16 真实两次幂等同步（6/6 PASS）与 Metabase 5 套看板核验 SQL；落地含双口径异动与不完整周期防误比保护的 Daily / Weekly / Monthly 自动化报表 |
| **10. 商业沟通与方法学边界意识（相关性 ≠ 因果性、拒绝虚构指标）** | 全部专项报告与 `reports/INTERVIEW_GUIDE.md`、`reports/PORTFOLIO_SUMMARY.md` | 显式声明抽样边界、估值近似口径、左/右截断影响及观察性分析的非因果边界，杜绝夸大或伪造线上增长成果 |
