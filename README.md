# Hyperliquid Exchange Business Analytics & dbt Warehouse

> **End-to-End Web3 Exchange Business Analytics Portfolio** | Built on **1,067,648 real on-chain records** from a **200-account stratified sample** of Hyperliquid trading addresses over 180 days (`2026-06-06` to `2026-12-03`, 179 full UTC calendar days).
>
> **Tech Stack**: `Python` · `SQL` · `DuckDB` · `dbt Core` (25 models: 18 tables + 7 views, 80/80 tests) · `PostgreSQL 16` · `Metabase BI`

[English Summary](#english-summary) · [核心业务发现](#核心业务发现) · [可视化看板与图表](#可视化看板与图表) · [数仓架构与复现](#数仓架构与复现) · [最终审计报告](AUDIT_FINAL_REPORT.md)

---

## English Summary

This project simulates the analytical workflow of a **Web3 Exchange Data Analyst / Analytics Engineer** using 100% real, public Hyperliquid API data (zero synthetic users or simulated trades):

- **Modern Data Warehouse (`dbt Core` + `DuckDB` → `PostgreSQL 16`)**: Built **25 dbt models (18 tables + 7 views)** across `ODS/Staging → DWD/DWS → ADS Marts`, covering **923,572 trades**, **111,903 funding events**, and **32,173 transfers**, passing **80/80 dbt tests** and 2-run idempotent PostgreSQL 16 parity checks (`ads_trading_overview`: 43 cols, `ads_fee_analysis`: 24 cols).
- **Explicit 6-State Account Coverage (`N = 200` stratified addresses)**: `93` complete active with trades, `57` hard-truncated at the 10k API cap, `32` zero-fill accounts (`20` no activity + `11` funding/ledger-only + `1` non-fill partial), `17` fills API failed, and `1` fills partial success (`93 + 57 + 32 + 17 + 1 = 200`). API-failed accounts remain `NULL` (never zero-filled).
- **Volume Attribution (LMDI)**: Decomposed a **+127.26% MoM** (`+$150.71M`) volume increase in the fixed complete cohort (`93` accounts) into **trades per active account (+49.4%)**, **active accounts (+38.1%)**, and **average trade size (+12.6%)** with `$0.00` residual error (using exact logarithmic-mean limit when $V_0 = V_1$).
- **Retention & Cohort Analysis**: Measured **D1 56.52%** (Wilson 95% CI `[46.33%, 66.19%]`), **D7 rolling repeat 85.56%**, and **Days 24–30 interval repeat rate 67.07%** (not to be confused with weekly Cohort W4) using calendar-day calibrated denominators. *Important*: cohort entry is **first observed trade within the 180-day window**, NOT true wallet registration or lifetime first trade.
- **Point-in-Time RFM Segmentation**: Built 30-day rolling RFM tiers evaluated strictly up to each month-end cutoff (`N = 125` complete-history eligible accounts on `2026-11-30`), where **4 `VIP_WHALE` accounts (3.2%)** generated **66.72% of volume** and **64.63% of protocol net fees**.
- **Fee Monetization (All Priced vs. Rate-Aligned Sample)**:
  - **All priced fees (`fee_usd IS NOT NULL`)**: User total fee **`$1,122,573.84`**, Protocol net fee **`$897,516.61`**, Builder fee **`$225,057.23`**, Maker rebates **`$5,249.40`**. Separately, all priced trade notional (`notional_usd IS NOT NULL`) totals **`$3,677.29M`** — note that these two totals do **not** share the exact same trade subset and must not be divided directly.
  - **Effective-fee-rate aligned sample (strictly trades where BOTH notional & fee are priced)**: User total fee **`$1,122,007.41`**, Protocol net fee **`$896,989.42`** on `$3,674.14M` aligned notional (**`2.4414 bps`** blended protocol net fee rate).
  - **Builder Fee & Valuation Assumptions**: Builder fees are valued in USD under the native `fee_token` convention (1:1 USD for stablecoins such as USDC, EOD daily close proxy for non-stablecoin tokens; unpriced tokens remain `NULL`).
- **Anomaly Attribution & Automated BI**: Built a 14-day rolling Z-Score / MAD anomaly monitor flagging `11` coverage-sensitive days separately from `3` representative fixed-cohort spikes (where Top 1 single-account share reached `69.6%–93.7%`), plus a 16-query **SQL Casebook**, automated **Daily / Weekly / Monthly** reports, and **5 Metabase dashboards** (20 verified PostgreSQL queries).

---

## 项目概览与数据边界声明

| 维度 | 核心指标 | 边界与诚实说明 |
| --- | --- | --- |
| **数据源与抽样** | Hyperliquid 公开 API（180 天真实链上数据） | `200` 个分层抽样地址；反映**样本账户侧**行为规律，**不等同于全平台撮合总量或全站营收** |
| **六态覆盖统计** | `93` 完整有成交 · `57` 硬截断 · `32` 无成交 · `17` 失败 · `1` 部分成功 | 合计 `200` 户（32 无成交含 20 零活动 + 11 仅资金费/账本 + 1 非成交部分失败）；失败户严禁填 0 |
| **数仓模型** | `dbt Core` **25 个模型（18 张表 + 7 个视图）** | `Staging (7 views) → Intermediate (12 tables) → Marts (6 tables)`；`dbt test` **80/80 PASS** |
| **手续费双口径** | 全量已估值净费 `$897,516.61`；费率对齐样本净费 `$896,989.42` | 费率计算严格要求分子分母同集对齐（`$3,674.14M`）；区分第三方 Builder Fee (`$225,057.23`) |
| **估值限制** | 明确披露 4 项近似边界 | HIP-3 市场存在报价币种推断；稳定币按 1:1 USD 估值；Builder Fee 按原生 `fee_token` 币种口径折算（稳定币 1:1、非稳定币按日终 EOD 收盘价近似估值）；无法估值费用保留 `NULL` |

---

## 核心业务发现

1. **交易经营与 LMDI 精确归因**（[TRADING_PERFORMANCE_REPORT.md](reports/TRADING_PERFORMANCE_REPORT.md)）
   - 固定完整样本（93 户）10→11 月成交额环比 **`+127.26%`**（`+$150.71M`）；三因子拆解来自人均成交笔数（`+$74.44M`, `49.4%`）、活跃账户数（`+$57.35M`, `38.1%`）与平均单笔规模（`+$18.92M`, `12.6%`）。
2. **账户留存与活跃度**（[RETENTION_ANALYSIS_REPORT.md](reports/RETENTION_ANALYSIS_REPORT.md)）
   - 以窗口内**首次观察成交日**（非真实注册日或历史首笔交易）为 Cohort 起点、校准观察窗口分母后，实测 **D1 留存 `56.52%`**（Wilson 95% CI `[46.33%, 66.19%]`）、**D7 滚动复交易 `85.56%`**、**第 24–30 天区间复交易率 `67.07%`**（注意与周度 Cohort W4 区分）。
3. **截断时点 PIT RFM 账户分层**（[ACCOUNT_SEGMENTATION_REPORT.md](reports/ACCOUNT_SEGMENTATION_REPORT.md)）
   - 在 `2026-11-30` 完整历史合格池（`N=125`，仅使用截至当日的 30 天历史特征）中，仅 **4 户 `VIP_WHALE`（3.2%）** 贡献了 **`66.72%`** 成交额与 **`64.63%`** 协议净费。
4. **手续费变现与 HIP-3 分成敏感性**（[FEE_ANALYTICS_REPORT.md](reports/FEE_ANALYTICS_REPORT.md)）
   - 原生 `PERP` 协议净费率 **`2.920 bps`**，`PERP_HIP3` 因第三方 Builder Fee 分成净费率降至 **`0.664 bps`**；剔除报价推断的 `PERP_HIP3` 后，综合协议净费率由 `2.441 bps` 升至 **`2.955 bps`**。
5. **经营异动监控与 6 步归因**（[ANOMALY_ATTRIBUTION_REPORT.md](reports/ANOMALY_ATTRIBUTION_REPORT.md)）
   - 14 日滚动 Z-Score 与 MAD 监控将 11 个仅在全样本触发的异常日单独标记为 `coverage-sensitive anomalies` 待核查；3 个固定完整样本代表性异常日的 Top 1 单一账户贡献度达 **`69.6%–93.7%`**。

---

## 可视化看板与图表

### 1. 交易经营与 LMDI 归因
![Trading Performance & LMDI Attribution](reports/figures/p3_01_trading_performance.png)

### 2. PIT RFM 账户分层与价值集中度
![Account Segmentation](reports/figures/p3_03_account_segmentation.png)

### 3. 手续费变现与有效费率拆解
![Fee Analytics](reports/figures/p3_04_fee_analytics.png)

### 4. Metabase BI 看板实测（PostgreSQL 16 直连）
![Metabase Dashboard Card](reports/figures/%E5%8D%A1%E7%89%87%201-1%EF%BC%9A%E6%80%BB%E6%88%90%E4%BA%A4%E9%A2%9D%E4%B8%8E%E5%8D%8F%E8%AE%AE%E5%87%80%E8%B4%B9%E5%AF%B9%E7%85%A7.png)

---

## 数仓架构与复现（从空环境开始）

```bash
# 1. 创建独立虚拟环境并安装锁定依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock.txt

# 2. 从 Hyperliquid 公开 API 采集 200 抽样账户原始数据（支持断点续传）
# 注意：由于 Hyperliquid 公开接口对单户历史返回存在 10,000 条硬截断且实时滚动更新，
# 从空环境重新采集无法保证复现与 2026-12-03 冻结归档完全一致的逐条数据集。
.venv/bin/python src/ingest/collect_hyperliquid.py

# 3. 导入 DuckDB ODS 层并构建 25 个 dbt 模型（18 tables + 7 views）+ 80 项数据测试
.venv/bin/python src/warehouse/load_ods.py
.venv/bin/python src/warehouse/run_dbt.py -- build --profiles-dir dbt_project --project-dir dbt_project --threads 1
.venv/bin/python src/warehouse/run_dbt.py -- test  --profiles-dir dbt_project --project-dir dbt_project --threads 1

# 4. 运行不变式与 LMDI 边界单元测试
.venv/bin/pytest -v tests/

# 5. 生成 5 份专项分析报告、图表、SQL Casebook 与自动化日/周/月报
MPLBACKEND=Agg .venv/bin/python src/analysis/analyze_trading_performance.py
.venv/bin/python src/reporting/generate_business_reports.py --type monthly --month 2026-11

# 6. 导出集市并同步至 PostgreSQL 16（支持 2 次幂等校验）+ 启动 Metabase BI
.venv/bin/python src/bi/export_marts_for_pg.py
.venv/bin/python src/bi/sync_marts_to_postgres.py
# 然后在 Metabase 中连接 PostgreSQL 16 并执行 bi/metabase_queries.sql 中的 20 张卡片 SQL
```

> 原始 API 响应脱敏样例、SHA-256 归档清单及 `SEED=42` 随机抽样对账结果（`fills 5/5`、`funding 5/5`、`transfers 5/5` 全量精确匹配）见 [`reports/evidence/raw_api_provenance_and_reconciliation.json`](reports/evidence/raw_api_provenance_and_reconciliation.json) 与 [`AUDIT_FINAL_REPORT.md`](AUDIT_FINAL_REPORT.md)。
