# DA1 最终业务有效性审计报告 (`AUDIT_FINAL_REPORT.md`)

## 1. 审计基线 Commit 与最终 Commit
- **项目仓库**：`charlottel1988/hyperliquid-exchange-analytics`（本地冻结基线目录 `/Users/charlottelee/Desktop/web3/exchange-business-analytics`）
- **审计分支**：`audit/final-business-validity`
- **审计基线 Commit**：`404397ab74a6cd84201f36ebd8fc8623031195e9`（`main` 保持基线不变，保留全部原始历史报告与提交）
- **审计原则**：优先维持冻结，仅修正公开文档口径偏差、LMDI 边界数学缺陷、同步最新 PostgreSQL 16 校验日志及补充原始数据独立抽查对账证明，**未扩大样本或重构核心数仓模块**。

---

## 2. 真实数据来源及独立抽查证据
- **官方来源**：Hyperliquid 公开 API (`https://api.hyperliquid.xyz/info`)，请求类型涵盖 `userFillsByTime`、`userFunding`、`userNonFundingLedgerUpdates`、`candleSnapshot`、`metaAndAssetCtxs`、`spotMetaAndAssetCtxs`。
- **采集日志**：`mode = full_200_archive_export_v2`，完成时间 `2026-12-03 14:58:09 UTC`，共发起 `221` 次请求、重试 `16` 次、失败 `2` 次（`SSLEOFError`，均已记录并保留 `NULL` 未填 0）。
- **原始归档与 SHA-256**：共 `211` 个原始文件（`200` 个 `accounts/*.json.gz` + `8` 个日线 candle JSON + `leaderboard_raw.json` / `meta_and_ctxs.json` / `spot_meta_and_ctxs.json`）。完整脱敏 API 响应样例与 SHA-256 清单归档于 [`reports/evidence/raw_api_provenance_and_reconciliation.json`](reports/evidence/raw_api_provenance_and_reconciliation.json)。
- **固定随机种子 (`SEED=42`) 独立对账结果**（原始 `.json.gz` vs DuckDB `main_intermediate.*`）：
  - `fills` → `fact_trades`：**`5 / 5`** 精确匹配（`tid`, `time_ms`, `price`, `size_base`, `fee_native` 误差 `< 1e-9`）
  - `funding` → `fact_funding`：**`5 / 5`** 精确匹配（`time_ms`, `symbol_key`, `funding_cashflow_usd` 误差 `< 1e-6`）
  - `ledger` → `fact_transfers`：**`5 / 5`** 精确匹配（`time_ms`, `tx_hash`, `ledger_type` 一致）

---

## 3. 发现的问题、影响范围及修复位置

| # | 审计发现的问题 | 影响范围 | 修复位置 |
| --- | --- | --- | --- |
| 1 | 公开 README 账户六态统计缺失 `1` 户 `PARTIAL_SUCCESS_FILLS` 与 `1` 户 `PARTIAL_SUCCESS_NON_FILL_FAILED`（加总仅 198 ≠ 200） | `README.md` 展示准确性 | `README.md` 统一核对为 `93` 完整有成交 + `57` 硬截断 + `32` 无成交（20 零活动 + 11 仅资金费/账本 + 1 非成交部分失败）+ `17` 失败 + `1` 部分成功 = `200` |
| 2 | 公开 README 混用了全量已估值净手续费（`$897,516.61`）与费率对齐样本净手续费（`$896,989.42`） | `README.md` 手续费口径 | `README.md` 显式区分两套口径及各自对应成交额基数 |
| 3 | 公开 README 将 25 个 dbt 模型笼统称为 "25 layered tables" | `README.md` 技术准确性 | 实测 `information_schema.tables` 确认并修正为 **25 个 dbt 模型（18 张表 + 7 个视图）** |
| 4 | `metrics_utils.py` 中 `lmdi_3factor()` 在 `abs(v1 - v0) < 1e-9` 时直接返回 `(0.0, 0.0, 0.0)`，导致总量不变但组成因子反向变动时丢失结构归因 | `src/analysis/metrics_utils.py` | 改为使用对数均值数学极限 `L = 0.5 * (v0 + v1)`，并新增 `tests/test_lmdi_boundary.py` 边界测试 |
| 5 | 公开仓库的 `reports/logs/pg_sync_verification.json` 停留在旧版（`ads_trading_overview` 40 列、`ads_fee_analysis` 22 列） | BI 同步证据一致性 | 同步更新为 `2026-12-04 10:17:06 UTC` 最新校验版（`43` 列 / `24` 列，6 张集市 PG16 幂等对账全部 PASS） |
| 6 | 过强表述（如“无未来泄露”“已剔除伪异常”）及估值限制披露不足 | `README.md` 业务严谨性 | 修正为证据支持表述，明确首次观察成交≠真实注册、明确 HIP-3 报价推断 / 稳定币 1:1 / Builder Fee / EOD 估值限制，补齐从空环境开始的完整复现步骤 |

---

## 4. 修复前后结果对照

| 检查项 | 修复前 (`404397a`) | 修复后 (`audit/final-business-validity`) |
| --- | --- | --- |
| 账户覆盖加总 | 93+57+17+31 = 198（漏记 2 户部分状态） | **93+57+32+17+1 = 200（精确闭环）** |
| dbt 模型结构描述 | 25 layered tables | **25 dbt models（18 tables + 7 views）** |
| 协议净手续费口径 | 仅列 `$896,989.42` | 全量已估值 **`$897,516.61`**；费率对齐样本 **`$896,989.42`**（`$3,674.14M` → `2.4414 bps`） |
| LMDI `V0 == V1`（因子反向变化） | 错误返回 `(0.0, 0.0, 0.0)` | 正确返回 `(+693,147.18, 0.0, -693,147.18)`，加和误差 `< 1e-6` |
| PostgreSQL 16 校验列数 | `ads_trading_overview` 40 / `ads_fee_analysis` 22 | **`ads_trading_overview` 43 / `ads_fee_analysis` 24（全部 PASS）** |
| 原始 API 抽查对账 | 仅文档声明 | `SEED=42` 实测 `fills 5/5`、`funding 5/5`、`transfers 5/5` 全部精确匹配 |

---

## 5. 真实业务可用范围与不可用范围
- **可用范围**：展示交易所 DA / AE 的现代数仓建模能力（dbt 分层、80 项质量测试、PostgreSQL + Metabase 同步）、存量交易经营分析框架（LMDI 拆解、留存分母校准、PIT RFM、手续费率分子分母对齐、异动归因）。
- **不可用范围**：**不可**将 200 户分层抽样结果直接外推为 Hyperliquid 全平台总成交额、全站 DAU 或平台总营收；**不可**将“窗口内首次观察成交日”当作真实用户注册日；**不可**将 HIP-3 推断报价或 EOD 收盘价估值当作审计级精确财务账本。

---

## 6. 实际测试命令、执行日志及退出码
1. **LMDI 边界测试**（新增 `tests/test_lmdi_boundary.py`）：
   - 命令：`.venv/bin/python -u -c "import tests.test_lmdi_boundary as t; t.test_lmdi_equal_total_with_changing_composition(); t.test_lmdi_nonzero_change_exact_additivity(); print('DA1 LMDI boundary tests: 2/2 PASSED (exit 0)')"`
   - 结果：`DA1 LMDI boundary tests: 2/2 PASSED (exit 0)`（退出码 `0`）
2. **原始 API → DuckDB 独立抽查对账**（`SEED=42`）：
   - 结果：`Fills exact: 5 / 5`, `Funding exact: 5 / 5`, `Transfers exact: 5 / 5`（退出码 `0`）
3. **既有冻结测试证据**：`reports/logs/dbt_build.log` (105/105 PASS)、`reports/logs/dbt_test.log` (80/80 PASS)、`reports/logs/pg_sync_verification.json` (6/6 marts 2-run idempotency PASS)。

---

## 7. 剩余限制与未解决事项
- `57` 个高频账户触及 Hyperliquid API `10,000` 条硬截断上限，长窗口趋势与留存分析必须限定在 `93` 个固定完整历史样本内进行。
- `17` 个账户因上游 API 失败保留 `NULL`，未做插补。
- 非稳定币计价手续费与 Builder Fee 按原生 `fee_token` 币种口径折算（稳定币假定 1:1 USD，非稳定币采用日终 EOD 收盘价近似估值），未精确到成交秒级汇率。
- 由于 Hyperliquid 历史 API 存在单户 10,000 条滚动硬截断，从空环境重新运行采集脚本无法保证复现与 `2026-12-03` 冻结快照逐条完全一致的数据集。

---

## 8. 允许写入简历的真实成果表述
- **中文**：基于 Hyperliquid 公开 API 采集 200 个分层真实账户 180 天 106.8 万条交易/资金费/账本记录，搭建 DuckDB + dbt Core 分层数仓（25 个模型：18 表 + 7 视图，80/80 测试通过）并实现 PostgreSQL 16 幂等同步与 5 套 Metabase 看板；完成固定完整样本交易额 LMDI 三因子归因（+127.3% MoM）、窗口校准留存（D1 56.5%、第 24–30 天区间复交易率 67.1%）、截断时点 RFM 分层及手续费率分子分母对齐分析（协议净费率 2.44 bps）。
- **English**: Built an end-to-end DuckDB + dbt Core warehouse (25 models: 18 tables + 7 views, 80/80 tests passing) synced idempotently to PostgreSQL 16 & Metabase BI on 1.07M real Hyperliquid on-chain records (200 stratified accounts, 180 days); delivered LMDI volume attribution (+127.3% MoM in fixed cohort), calendar-calibrated retention (D1 56.5%, Days 24–30 interval repeat rate 67.1%), point-in-time RFM segmentation, and numerator/denominator-aligned protocol net fee analytics (2.44 bps).
