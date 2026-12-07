# 求职简历项目描述与作品集摘要 (`PORTFOLIO_SUMMARY.md`)

> **严格诚信原则**：以下中英文简历描述及项目介绍 **100% 基于本仓库真实可复现的数据、代码与分析产出**，绝不虚构任何“上线生产环境”“带动营收增长 X%”“提升用户留存/转化 Y%”等未经验证的虚假业务成果。

---

## 一、中文简历项目描述（适用于 Web3 Data Analyst / Trading Data Analyst / Analytics Engineer）

**Hyperliquid 链上交易所业务分析与现代数据仓库项目（独立项目）**  
`Python · DuckDB · Parquet · dbt Core · PostgreSQL 16 · Metabase · SQL`

- **真实数据采集与质量治理**：设计并实现支持加权限流、指数退避、断点恢复与固定窗口接口级 watermark 增量更新的 Hyperliquid API 采集管线；采用固定种子分层抽样获取 **200 个真实账户**（含 `INACTIVE_30D` 对照层修正幸存者偏差）在 180 天观察窗口内的 **106.8 万条真实业务事实记录**（`92.4 万` 笔成交、`11.2 万` 条资金费率、`3.2 万` 条资金流水）；建立 `fact_account_data_coverage` 六态覆盖模型，显式隔离 57 户 10k 硬截断账户与 18 户接口异常账户，严格保留 `NULL` 语义避免零填充失真。
- **dbt Core 分层数仓建设**：基于 `DuckDB + Parquet + dbt Core` 构建 **25 个规范数据模型**（Staging / Intermediate DWD & DWS / Marts ADS）与 **80 项自动化数据测试**（`dbt build` 105/105 PASS、`dbt test` 80/80 PASS），完成 PostgreSQL 16 DDL、CSV/Parquet 导出三方一致校验与两次幂等同步脚本。
- **五大专项业务分析与精确指标拆解**：
  - **交易经营与 LMDI 拆解**：对照全观察样本与固定完整历史样本（93 户），实现零残差三因子 LMDI 月度成交额拆解（误差 `$0.00`），量化 10→11 月完整样本 `+127.26%` 环比增长由人均频次（`49.4%`）、活跃账户数（`38.1%`）与单笔规模（`12.6%`）共同驱动。
  - **留存活跃与 PIT RFM 分层**：以账户最后完整观察自然日校准右截断分母并计算 Wilson 95% 置信区间（D1 `56.52%`、D7 滚动复交易 `85.56%`、D30 第 4 周 `67.07%`）；构建无未来信息泄漏的 30 天闭区间 PIT RFM 分层，发现完整合格池（`N=125`）中 3.2% 的鲸鱼账户贡献 `66.72%` 成交额与 `64.63%` 协议净费。
  - **手续费商业化与敏感性分析**：实证拆分用户总手续费、第三方 Builder Fee 与协议净手续费，分子分母同集对齐计算有效费率，并通过剔除 HIP-3 敏感性分析证实 HIP-3 高分成将协议综合净费率从 `2.955 bps` 稀释至 `2.441 bps`（同时发现 Top 10% 账户贡献 `62.20%` 协议净费）。
  - **异动监控与自动化报表**：采用前 14 自然日滚动 Z-Score 与 MAD 识别异常日，对 11 个覆盖敏感型异常日逐日核查，并对 3 个真实异常日完成 6 步增量贡献归因（Top 1 账户贡献 `69.6%–93.7%`）；沉淀 **16 个真实执行 SQL 案例集**、**5 套 Metabase 看板规范**及可按指定日期运行的 **Daily / Weekly / Monthly 自动化经营报表脚本**。

---

## 二、English Resume Bullet Points (Web3 Data Analyst / Analytics Engineer / Trading Data Analyst)

**Hyperliquid Exchange Business Analytics & Modern Data Warehouse (Independent Portfolio Project)**  
`Python | DuckDB | Parquet | dbt Core | PostgreSQL 16 | Metabase | SQL`

- **Data Ingestion & Coverage Governance**: Engineered a rate-limited, resumable, and idempotent Hyperliquid API pipeline with fixed-window endpoint-level watermarks, ingesting **1.07M real business records** (`923.6K` trades, `111.9K` funding events, `32.2K` transfers) across **200 stratified real accounts** (including an `INACTIVE_30D` control stratum to mitigate survivorship bias) over a 180-day window. Built a 6-state coverage model (`fact_account_data_coverage`) isolating 57 10k-cap truncated accounts and 18 API-failed/partial accounts while preserving strict `NULL` semantics.
- **dbt Core Warehouse & Data Quality**: Modeled **25 layered dbt models** (Staging → Intermediate DWD/DWS → Marts ADS) on DuckDB/Parquet with **80 automated data quality tests** (`dbt build`: 105/105 PASS; `dbt test`: 80/80 PASS), alongside PostgreSQL 16 schema DDL, idempotent sync verification, and unit tests for endpoint failure recovery and warehouse invariants.
- **Trading, Retention, RFM & Monetization Analytics**:
  - Contrasted All Observed vs. Fixed Complete Panel (`93` full-history active accounts) and implemented exact zero-residual **3-factor LMDI volume decomposition** (`$0.00` reconciliation error), attributing the `+127.26%` MoM complete-panel volume expansion (Oct→Nov) to trades/account (`49.4%`), active accounts (`38.1%`), and average trade size (`12.6%`).
  - Calibrated **D1/D7/D30 trading retention** (`56.52% / 85.56% rolling / 67.07% W4`) with account-level right-censoring on the last full observed UTC day and Wilson 95% CIs, explicitly framing cohort entry as first observed trade (non-registration) and observational frequency differences as non-causal.
  - Built leakage-free **Point-in-Time 30d RFM segmentation** (`N=125` complete-history pool, zero misclassification of truncated/failed accounts as dormant), showing `3.2%` VIP whale accounts contributed `66.72%` of 30d volume and `64.63%` of protocol net fees.
  - Separated **user total fees, Builder Fees, protocol net fees (`fee - builderFee`), and Maker rebates** on strictly numerator/denominator-aligned trades (`is_fee_rate_eligible`), with a **HIP-3 exclusion sensitivity analysis** showing net take rate shifting from `2.441 bps` to `2.955 bps` (`93.9%` net fee retained) and Top 10% accounts contributing `62.20%` of protocol net fees.
- **Anomaly Attribution & Automated Reporting**: Built a **14-calendar-day rolling Z-score vs. MAD** anomaly monitor triaging 11 `coverage-sensitive anomalies` day-by-day and conducting 6-step delta-contribution (`ΔV_i / ΔV_total`) attribution on 3 confirmed anomalies (Top 1 account driving `69.6%–93.7%` of daily delta). Delivered a **16-case executed SQL Casebook**, **5 Metabase dashboard SQL blueprints**, and parameterized **Daily / Weekly / Monthly automated reporting scripts**.
