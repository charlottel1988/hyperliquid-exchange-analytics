# Hyperliquid Exchange Business Analytics & dbt Warehouse

> **End-to-End Web3 Exchange Business Analytics Portfolio** | Built on **1,067,648 real on-chain records** from **200 stratified Hyperliquid trading accounts** over 180 days (`2026-06-06` to `2026-12-03`).
>
> **Tech Stack**: `Python` · `SQL` · `DuckDB` · `dbt Core` (25 models, 80/80 tests) · `PostgreSQL 16` · `Metabase BI`

[English Summary](#english-summary) · [核心业务发现](#核心业务发现) · [可视化看板与图表](#可视化看板与图表) · [数仓架构与交付物](#数仓架构与交付物) · [一键复现](#一键复现)

---

## English Summary

This project simulates the day-to-day analytical workflow of a **Web3 Exchange Data Analyst / Analytics Engineer** using 100% real, public Hyperliquid API data (zero synthetic users or simulated trades):

- **Modern Data Warehouse (`dbt Core` + `DuckDB` → `PostgreSQL 16`)**: Modeled 25 layered tables (`ODS/Staging → DWD/DWS → ADS Marts`) covering **923,572 trades**, **111,903 funding events**, and **32,173 transfers**, passing **80/80 dbt data quality tests** and idempotent PostgreSQL sync reconciliation.
- **Volume Attribution (LMDI)**: Decomposed a **+127.26% MoM** (`+$150.71M`) volume surge in the fixed complete cohort into **trades per active account (+49.4%)**, **active accounts (+38.1%)**, and **average trade size (+12.6%)** with `$0.00` residual error.
- **Retention & Cohort Analysis**: Measured **D1 56.52%** (Wilson 95% CI `[46.33%, 66.19%]`), **D7 rolling 85.56%**, and **W4 67.07%** using calendar-day calibrated denominators.
- **Point-in-Time RFM Segmentation**: Built leakage-free 30-day RFM tiers (`N=125` eligible accounts) showing **3.2% VIP whales (4 accounts)** generate **66.72% of volume** and **64.63% of net protocol fees**.
- **Fee Monetization & Anomaly Attribution**: Separated protocol net fee (`$896.99K`), builder fee (`$225.02K`), and maker rebates (`$5.25K`); built a 14-day rolling Z-Score / MAD anomaly monitor showing single-account concentration (`69.6%–93.7%`) on major spike days.
- **Automated Reporting & BI**: Delivered a 16-query **SQL Casebook**, automated **Daily / Weekly / Monthly** business reports, and **5 Metabase dashboards** (20 verified PostgreSQL queries).

---

## 项目概览（Data Scale & Architecture）

| 维度 | 核心指标 | 说明 |
| --- | --- | --- |
| **数据源** | Hyperliquid 官方公开 API（180 天真实链上数据） | `200` 个分层抽样真实交易账户（零模拟用户、零虚构交易） |
| **数据规模** | `1,067,648` 条业务事实记录 | `fact_trades` 92.36 万 · `fact_funding` 11.19 万 · `fact_transfers` 3.22 万 |
| **数仓建模** | `dbt Core` 分层数仓（25 个模型） | `ODS/Staging → DWD/DWS → ADS`；`dbt build` 105/105、`dbt test` **80/80 PASS** |
| **数据质量** | 接口覆盖状态显式建模 | 区分完整活跃（93 户）、截断（57 户）、接口失败（17 户）与零活动（31 户），避免将失败/截断户误判为休眠 |
| **BI 与自动化** | `PostgreSQL 16` + `Metabase` + 自动化脚本 | 5 大业务看板（20 张实测卡片）+ 一键生成 Daily / Weekly / Monthly 经营报告 |

---

## 核心业务发现

1. **交易经营与 LMDI 精确归因**（[TRADING_PERFORMANCE_REPORT.md](reports/TRADING_PERFORMANCE_REPORT.md)）
   - 固定完整样本（93 户）10→11 月成交额环比 **`+127.26%`**（`+$150.71M`）；
   - 零残差 LMDI 三因子拆解证实：主要来自**人均成交笔数**（`+$74.44M`，`49.4%`）与**活跃账户数**（`+$57.35M`，`38.1%`），其次为**平均单笔规模**（`+$18.92M`，`12.6%`）。
2. **账户留存与活跃度**（[RETENTION_ANALYSIS_REPORT.md](reports/RETENTION_ANALYSIS_REPORT.md)）
   - 按完整观察窗口校准分母后，实测 **D1 留存 `56.52%`**（Wilson 95% CI `[46.33%, 66.19%]`）、**D7 滚动复交易 `85.56%`**、**第 4 周留存 `67.07%`**。
3. **无未来泄露的 PIT RFM 账户分层**（[ACCOUNT_SEGMENTATION_REPORT.md](reports/ACCOUNT_SEGMENTATION_REPORT.md)）
   - 在完整历史合格池（`N=125`）中，仅 **4 户 `VIP_WHALE`（3.2%）** 贡献了 **`66.72%`** 成交额与 **`64.63%`** 协议净费，呈现典型的交易所头部集中特征。
4. **手续费变现与 HIP-3 分成敏感性**（[FEE_ANALYTICS_REPORT.md](reports/FEE_ANALYTICS_REPORT.md)）
   - 核算用户总费 `$1,122,007`、协议净费 `$896,989`、第三方 Builder Fee `$225,018`、Maker 返佣 `$5,249`；
   - 原生 `PERP` 协议净费率 **`2.920 bps`**，而 `PERP_HIP3` 因第三方 Builder Fee 分成，净费率降至 **`0.664 bps`**；Top 10% 账户贡献 **`62.20%`** 协议净费。
5. **经营异动监控与 6 步归因**（[ANOMALY_ATTRIBUTION_REPORT.md](reports/ANOMALY_ATTRIBUTION_REPORT.md)）
   - 采用 14 日滚动 Z-Score 与 MAD 监控成交额异动，剔除数据覆盖波动导致的伪异常；3 个代表性真实异常日的 Top 1 单一账户贡献度高达 **`69.6%–93.7%`**。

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

> 完整 20 张 Metabase 看板实测截图与 SQL 均归档于 [`bi/metabase_queries.sql`](bi/metabase_queries.sql) 与 [`reports/DASHBOARD_GUIDE.md`](reports/DASHBOARD_GUIDE.md)。

---

## 数仓架构与交付物

```text
├── dbt_project/                  # dbt Core 分层数仓（staging → intermediate → marts + 80 tests）
├── src/
│   ├── ingest/                   # 限流 / 退避 / 断点续传 / 幂等增量采集器
│   ├── warehouse/                # DuckDB ODS 导入与 dbt 封装
│   ├── analysis/                 # 5 大业务专项分析脚本 + SQL Casebook 生成器
│   ├── reporting/                # 自动化 Daily / Weekly / Monthly 报告生成器
│   └── bi/                       # BI 集市导出与 PostgreSQL 16 幂等同步校验
├── bi/metabase_queries.sql       # 20 条 Metabase BI 生产级 SQL
├── reports/
│   ├── BUSINESS_ANALYSIS_REPORT.md   # 综合经营分析报告
│   ├── SQL_CASEBOOK.md               # 16 个真实执行 SQL 业务分析案例
│   ├── DASHBOARD_GUIDE.md            # 5 大 Metabase Dashboard 设计文档
│   ├── automated/                    # 自动生成的日报 / 周报 / 月报样例
│   └── figures/                      # 5 张专项图表 + 20 张 Metabase 实测截图
└── tests/                        # 采集状态分类、幂等性、费率口径与数仓不变式单测
```

---

## 一键复现

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock.txt

# 1. 构建 25 个 dbt 模型并运行 80 项数据质量测试
.venv/bin/python src/warehouse/run_dbt.py -- build --profiles-dir dbt_project --project-dir dbt_project --threads 1
.venv/bin/python src/warehouse/run_dbt.py -- test  --profiles-dir dbt_project --project-dir dbt_project --threads 1

# 2. 运行工程与口径不变式单测
.venv/bin/pytest -v tests/

# 3. 生成全部专项分析报告、图表与自动化经营报表
MPLBACKEND=Agg .venv/bin/python src/analysis/analyze_trading_performance.py
.venv/bin/python src/reporting/generate_business_reports.py --type monthly --month 2026-11
```

> **数据边界说明**：本项目基于 200 个分层抽样真实地址构建，分析结论反映样本账户侧的交易行为与结构规律，不等同于 Hyperliquid 全站撮合总量或全平台营收。
