# Exchange Business Analytics — Phase 3 验收与复现报告 (`PHASE3_VALIDATION_REPORT.md`)

- **分支**：`feature/exchange-business-analytics`
- **基线 Commit**：`55c90b5820ab85bf06f75a61758de2c7b98de9f3`（Phase 2 验收基线）
- **数据库**：`exchange-business-analytics/data/analytics.duckdb`（复用既有 200 个真实账户、1,067,648 条事实记录，未重新采集全量数据）
- **阶段边界遵守情况**：未修改项目一（`perp-funding-factors`、`exchange-kyt-aml`、`workbench`）及 `main` 分支；未新增机器学习模型；未提前进入 Phase 4（PostgreSQL 实时同步与 Metabase Dashboard 构建）。

---

## 1. 数仓构建与测试独立验收证据（dbt build vs. dbt test）

Phase 3 对 3 个 dbt 模型做了业务口径增强（`fact_trades` 细分 `notional_valuation_status` 显式区分 `HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN`、`ads_account_segmentation` 增加 `has_full_30d_obs_window` 与 `EXCLUDED_PARTIAL_FILLS` 隔离、`ads_anomaly_monitoring` 增加 Rolling 14d MAD 稳健 Z-Score、Fixed Complete Panel 异动及 `top_delta_symbol_key` 真实变动归因列），并分别独立执行和归档了 `dbt build` 与 `dbt test`：

| 检查项 | 执行命令 | 结果汇总 | 耗时 | 独立证据文件 |
| --- | --- | --- | --- | --- |
| **dbt build** | `.venv/bin/python src/warehouse/run_dbt.py build --save-results dbt_project/target/build_run_results.json --log-file reports/logs/dbt_build.log` | `PASS=105 WARN=0 ERROR=0 SKIP=0 TOTAL=105`（25 模型 + 80 测试） | `8.08s` | `dbt_project/target/build_run_results.json`、`reports/logs/dbt_build.log` |
| **dbt test** | `.venv/bin/python src/warehouse/run_dbt.py test --save-results dbt_project/target/test_run_results.json --log-file reports/logs/dbt_test.log` | `PASS=80 WARN=0 ERROR=0 SKIP=0 TOTAL=80` | `3.17s` | `dbt_project/target/test_run_results.json`、`reports/logs/dbt_test.log` |

---

## 2. Phase 2 遗留工程不变式与幂等性单元测试（4/4 PASS）

执行 `.venv/bin/pytest -v tests/test_phase2_invariants.py`（日志已归档至 `reports/logs/pytest_phase2_invariants.log`）：

- `test_six_state_endpoint_classification` — **PASSED**（验证六态接口采集分类状态机与边界条件）
- `test_independent_endpoint_failure_recovery` — **PASSED**（验证 `fills` / `funding` / `ledger` 三接口独立失败检测与断点恢复逻辑）
- `test_fixed_window_incremental_watermark_idempotency` — **PASSED**（验证固定时间窗口增量更新及接口级 watermark 重复执行严格幂等）
- `test_real_warehouse_reconciliation_and_null_invariants` — **PASSED**（验证真实数仓中 `API_FAILED` 不零填充，且 57 户截断、1 户部分成功、17 户失败账户在 `ads_account_segmentation` 中零误判为 `DORMANT_OVER_30D`）

---

## 3. 项目一（30 项原有测试）隔离与零破坏验证

1. **Git 变更范围隔离验证**：通过 `git diff --name-only 41b623f..HEAD` 确认本次分支全部改动均严格限定在 `exchange-business-analytics/` 目录内，项目一（`perp-funding-factors`、`exchange-kyt-aml`、`workbench`）的数据库、代码、配置与测试文件 **0 字节修改**。
2. **环境隔离说明（如实披露）**：
   - `exchange-business-analytics/.venv`（Python 3.9.6，`duckdb==1.4.5`）与根目录 `.venv`（Python 3.11.8，`duckdb==2.0.1`）完全隔离。
   - 由于项目一原有 DuckDB 文件由 `duckdb==2.0.1`（storage v999）创建，无法在模块 `.venv` 的 `duckdb==1.4.5`（支持 v64–v67）下读取；同时根目录 `.venv` 指向 `/opt/anaconda3/envs/python/bin/python3`，在当前受限沙箱内会被阻塞挂起。
   - **本地原生终端一键复测命令**（在非沙箱原生终端执行）：
     ```bash
     cd /Users/charlottelee/Desktop/web3
     .venv/bin/pytest -v exchange-kyt-aml/tests workbench/test_workbench_smoke.py perp-funding-factors/tests
     ```

---

## 4. Phase 3 全部交付物清单与核验状态

| 序号 | 交付文件 | 生成脚本 | 关键核验结论 |
| --- | --- | --- | --- |
| 1 | `reports/TRADING_PERFORMANCE_REPORT.md` + `figures/p3_01_trading_performance.png` | `src/analysis/analyze_trading_performance.py` | 全部样本 vs 固定完整样本对照；月度 LMDI 三因子拆解对账误差 `$0.00` |
| 2 | `reports/RETENTION_ANALYSIS_REPORT.md` + `figures/p3_02_retention_engagement.png` | `src/analysis/analyze_retention.py` | 账户级右截断有效分母（D1: 93, D7: 90, D30: 83）；Cohort 明确非注册日 |
| 3 | `reports/ACCOUNT_SEGMENTATION_REPORT.md` + `figures/p3_03_account_segmentation.png` | `src/analysis/analyze_segmentation.py` | `2026-11-30` PIT 快照（`N=125` 完整合格池，与全样本 200 户精确对账 `125+57+17+1=200`）；含 10→11 月迁移矩阵 |
| 4 | `reports/FEE_ANALYTICS_REPORT.md` + `figures/p3_04_fee_analytics.png` | `src/analysis/analyze_fees.py` | `is_fee_rate_eligible` 分子分母同集对齐；HIP-3 报价推断显式披露；量价拆解误差 `$0.00` |
| 5 | `reports/ANOMALY_ATTRIBUTION_REPORT.md` + `figures/p3_05_anomaly_attribution.png` | `src/analysis/analyze_anomalies.py` | Rolling 14d Z-Score vs MAD 对比；隔离 11 个截断伪异常；3 个真实异常日 6 步真实变动归因（`ΔV_i / ΔV_total`） |
| 6 | `reports/SQL_CASEBOOK.md` | `src/analysis/build_sql_casebook.py` | 16 个覆盖 CTE/窗口函数/环比/留存/RFM/帕累托/异常监控/DQ 核对的真实执行 SQL 案例 |
| 7 | `reports/BUSINESS_ANALYSIS_REPORT.md` | 综合撰写（100% 基于上述实测输出） | 完整回答指标变化原因、核心驱动因子与落地建议 |
| 8 | `reports/PHASE3_VALIDATION_REPORT.md` | 验收汇总 | 本文档 |

---

## 5. 依赖与环境记录
- 为在不干扰项目一根环境的前提下生成高分辨率分析图表，已在独立模块环境 `exchange-business-analytics/.venv` 中安装 `matplotlib==3.9.4` 并同步锁定至 `exchange-business-analytics/requirements.lock.txt`。
- 所有 6 个 Phase 3 脚本均可在 `exchange-business-analytics/` 目录下通过 `.venv/bin/python src/analysis/<script>.py`（设置 `MPLBACKEND=Agg`）一键复现。
