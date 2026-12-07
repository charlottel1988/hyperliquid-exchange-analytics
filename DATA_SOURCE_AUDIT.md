# Hyperliquid 交易所业务分析 — 第一阶段：数据源可行性审计报告 (`DATA_SOURCE_AUDIT.md`)

- **审计时间**：`2026-12-03 08:41 UTC`
- **工作分支**：`feature/exchange-business-analytics`（基于 `research/project1-business-effectiveness` 最新提交 `41b623f` 新建）
- **实测探针代码**：`exchange-business-analytics/src/audit_api_feasibility.py`
- **实测原始快照**：`exchange-business-analytics/data/audit_probe_summary.json`
- **核心原则**：100% 基于真实公开可追溯接口实测，**零模拟用户、零虚构交易、零编造注册/KYC/广告/充提记录**。

---

## 一、现有仓库、DuckDB 数仓、测试与环境盘点

### 1.1 Git 与仓库完整性确认
- **分支隔离**：已新建并切换至独立分支 `feature/exchange-business-analytics`；`main`、`feature/project1-v3-final`、`research/project1-business-effectiveness` 均保持原样未修改。
- **现有模块与数仓资产**（全部只读盘点，未做任何写入或破坏）：
  - `perp-funding-factors/data/warehouse.duckdb`（`5.0 GB`）：包含 `silver`（6 表，含 `52.4M` 行 `metrics_5m`）、`gold`（3 表）、`gold_v2`（4 表）、`backtest_v3`（6 表）、`meta`（4 表）。
  - `exchange-kyt-aml/data/kyt_warehouse.duckdb`（`81 MB`）：包含 `silver`（2 表）、`silver_v3`（8 表/视图）、`gold`（3 表）、`gold_v3`（9 表）、`meta`（1 表）。
  - `docs/`：已完备 `ARCHITECTURE.md`、`DATA_DICTIONARY.md`、`METRIC_DICTIONARY.md`、`TECHNICAL_AUDIT_FINAL.md`、`FINAL_VERIFICATION_LOG.md`、`INTERVIEW_GUIDE.md`、`JD_REQUIREMENTS_MAPPING.md`。
  - `workbench/`：7 页面统一风控工作台，现有全仓库 **30 / 30 项 `pytest` 测试通过**。

### 1.2 本地依赖环境核查
- **已安装**：Python `3.11.8`（`/Users/charlottelee/Desktop/web3/.venv`）、`duckdb 2.0.1`、`pandas 3.1.1`、`pyarrow 26.0.1`。
- **尚未安装（进入第二阶段前需确认）**：`dbt-core` 与 `dbt-duckdb` 尚未安装在 `.venv` 中；BI 工具（Metabase / Superset）也需在第四阶段按需部署或采用轻量 Docker/本地连接方案。

---

## 二、Hyperliquid 官方公开 API 与历史数据源实测结果

本次对 Hyperliquid 官方 REST Info 接口（`POST https://api.hyperliquid.xyz/info`）及官方前端榜单数据源（`GET https://stats-data.hyperliquid.xyz/Mainnet/leaderboard`）进行了真实在线只读探针测试，全部返回 **HTTP 200 OK**。

### 2.1 接口可访问性、字段与覆盖范围汇总

| 数据源 / 接口 | 实测状态 | 单页上限 / 历史窗口 | 关键可用字段（实测已验证） | 对应目标数仓表 |
|---|---|---|---|---|
| `metaAndAssetCtxs` | **HTTP 200** | 全市场快照（**235 个合约**：179 活跃 + **56 已下架 `isDelisted`**；24h 成交额 `$8.70B`，总 OI `$6.39B`） | `name`, `szDecimals`, `maxLeverage`, `marginTableId`, `isDelisted`, `funding`, `openInterest`, `dayNtlVlm`, `markPx`, `oraclePx`, `premium` | `dim_symbol` |
| `candleSnapshot` (`1d`) | **HTTP 200** | 最多 5,000 根 K 线；实测 BTC 日线返回 **1,433 根**（`2023-01-01` → `2026-12-03`） | `t`, `T`, `s`, `i`, `o`, `h`, `l`, `c`, `v`, `n` | `dim_date` / 市场行情参考与异动归因 |
| `fundingHistory` | **HTTP 200** | 500 条/页（小时级）；实测 BTC 最早可追溯至 **`2023-05-12 00:00 UTC`** | `coin`, `fundingRate`, `premium`, `time` | 市场级资金费率基准 |
| `stats-data.../Mainnet/leaderboard` | **HTTP 200** (`38.6 MB`) | 全站榜单快照：**47,134** 个账户（近 30 天有成交 **19,202** 个；净值 ≥ `$1K` 有 `20,658` 个，≥ `$100K` 有 `11,263` 个） | `ethAddress`, `accountValue`, `windowPerformances` (`day`/`week`/`month`/`allTime` 的 `pnl`/`roi`/`vlm`) | `dim_account`（分层抽样池之一） |
| `recentTrades` | **HTTP 200** | 实时最新成交；实测仅 BTC/ETH/SOL 3 个币种即抽取 **40 个**去重真实活跃地址 | `coin`, `side`, `px`, `sz`, `time`, `hash`, `tid`, `users[2]`（含买卖双方地址） | `dim_account`（补充中小/非榜单活跃户） |
| `userFillsByTime` | **HTTP 200** | **2,000 条/页，按时间升序返回；每账户硬性上限仅保留最近 10,000 条成交** | `coin`, `px`, `sz`, `side`, `time`, `startPosition`, `dir`, `closedPnl`, `crossed`（True=Taker, False=Maker）, `fee`, `feeToken`, `builderFee`, `hash`, `oid`, `tid`, `twapId` | **`fact_trades`**（核心成交与手续费表） |
| `userFunding` | **HTTP 200** | 500 条/页（小时级结算）；实测单账户可覆盖 180 天完整历史 | `time`, `hash`, `delta.{coin, usdc, szi, fundingRate, nSamples}` | **`fact_funding`** |
| `userNonFundingLedgerUpdates` | **HTTP 200** | **2,000 条/页**；实测返回真实充提、划转、现货划转、强平、质押与借贷流水 | `time`, `hash`, `delta.type`（实测包含 `deposit`, `withdraw`, `send`, `spotTransfer`, `subAccountTransfer`, `cStakingTransfer`, `borrowLend`, `liquidation`, `spotGenesis`） | **`fact_transfers`**（完全可行） |

> **关于 Hyperliquid 官方 S3 归档（`s3://hl-mainnet-node-data` / `s3://hyperliquid-archive`）的评估**：官方文档明确说明 S3 为 **AWS Requester-Pays（下载者付费）** 且需 LZ4 解压解析全节点流水，体积庞大且无持续更新保证。本项目定位为轻量化、可复现、零付费依赖的业务分析作品集，因此**不采用付费 S3 全节点下载**，而是采用「官方公开 Info API + Leaderboard 分层抽样 + 严格披露样本边界与截断标记」的务实方案。

---

## 三、多层级真实账户实测探针详情（180 天窗口：`2026-06-06` → `2026-12-03`）

为验证不同交易频率账户的真实覆盖跨度、截断风险与脏数据特征，我们对 5 个不同层级的真实地址执行了正向分页实测：

| 抽样层级 | 真实地址（脱敏前6后4） | 成交分页数 | 原始行数 | 去重 `tid` | 边界重复 `tid` | 实测覆盖跨度 | Taker / Maker | 手续费币种 (`feeToken`) | `builderFee` 笔数 | 资金费首批 | 资金流水首批及类型 |
|---|---|---|---:|---:|---:|---:|---|---|---:|---:|---|
| 榜单超大户 (`30dVlm=$24.4B`) | `0x87f9...ce2cf` | `[623]` | 623 | 623 | 0 | **0.11 天** | 1 / 622 | `USDC` | 0 | 2 | 2,000 (`send`, `withdraw`, `subAccountTransfer`) |
| 榜单中位活跃 (`30dVlm=$966K`) | `0xc77d...f70ee` | `[2000, 924]` | 2,924 | 2,911 | **13** | **155.33 天** | 2,911 / 0 | `USDC` | 0 | 225 | 34 (`spotTransfer`, `send`, `borrowLend`) |
| 榜单尾部散户 (`30dVlm=$14.1K`) | `0xc098...043ba` | `[2000, 1606]` | 3,606 | 3,602 | **4** | **179.55 天** | 3,602 / 0 | **`HYPE, USDC, USOL, UZEC`** | 0 | 447 | 22 (`send`, `spotTransfer`, `borrowLend`) |
| 实时成交样本 1 | `0xd930...4df6f` | `[423]` | 423 | 423 | 0 | **20.74 天** | 423 / 0 | `USDC` | **423 (100%)** | 24 | 25 (`send`) |
| 实时成交样本 2 | `0xfdce...8c3f5` | `[528]` | 528 | 528 | 0 | **179.80 天** | 528 / 0 | `USDC` | 0 | 370 | 0 |

### 实测暴露出的 5 个关键数据工程与业务口径陷阱（必须在建模前处理）

1. **分页方向与同毫秒边界重复 `tid`**：
   - 实测确认 `userFillsByTime` **按时间升序返回**（而非部分第三方文档误写的降序）。
   - 若使用 `next_start = max_time + 1` 翻页会漏掉同毫秒的多笔撮合成交；必须使用 `next_start = max_time` 并在 Staging/DWD 层按 `(account_address, tid)` 严格去重（本次实测即在 2 页切换处捕获 13 条和 4 条真实边界重复 `tid`）。
2. **10,000 条成交硬截断（High-Frequency Truncation）**：
   - Hyperliquid `userFillsByTime` 仅保留每账户最近 **10,000 条**成交。超高频做市商/鲸鱼在几小时到几天内就会冲破 10,000 条上限（导致历史被左截断），而中位活跃户和普通散户（如实测样本 2、3、5）可完整覆盖 **155–180 天**！
   - **治理方案**：在 `dim_account` 中必须新增字段 `is_fill_history_truncated`（是否触达 10,000 条上限或存在左侧时间截断），在留存（Cohort Retention）和长周期归因分析中显式区分「完整历史账户」与「高频截断账户」，绝不混算。
3. **手续费多币种混杂（`USDC` vs 现货代币）与 `builderFee`**：
   - `userFillsByTime` 同时返回永续合约和 Hyperliquid 现货成交，实测尾部散户的 `feeToken` 包含 `HYPE`、`USOL`、`UZEC`、`USDC`！**严禁直接对不同 `feeToken` 的 `fee` 数值做 `SUM(fee)` 汇总**，必须在 `fact_trades` 中拆分为 `market_type`（`PERP` vs `SPOT`，现货币种通常含 `/` 或 `@` 前缀）、`fee_token`、`fee_amount_native`、`fee_usd`（仅 `USDC` 直接计入，非 `USDC` 标空或显式折算并标记口径），并单独记录 `builder_fee_usd`（前端/第三方路由分成）与 `exchange_fee_usd`（含 Maker 负费率返佣）。
4. **首次观察时间 ≠ 平台注册时间**：
   - 链上永续交易所无传统「注册/KYC」事件；`first_observed_trade_time` 仅代表在采样窗口内首次观察到的成交时间，**不可等同于真实注册时间**。Cohort 留存严格定义为「**基于采样窗内首次交易周/月的活跃交易留存（First-Observed Activity Cohort Retention）**」。
5. **地址抽样偏差与幸存者偏差控制**：
   - **纯 Leaderboard 抽样的问题**：Leaderboard 偏重净值/成交额靠前的存续账户，遗漏了小额、新进和已流失散户。
   - **拟采用的正式分层抽样方案（约 150–250 个真实账户，兼顾代表性与 API 速率限制）**：
     - **A 层（Leaderboard 分层随机抽样，约 120–180 户）**：按近 30 天成交额分位数（Top 1% 超大户 / P90–P99 活跃大户 / P50–P90 中腰部 / P10–P50 普通活跃 / 30d=0 但历史有交易的休眠回流观察组）各层固定随机种子抽样，显式纳入休眠/已流失样本以缓解幸存者偏差！
     - **B 层（`recentTrades` 跨币种实时成交抽样，约 40–60 户）**：从 BTC、ETH、SOL 及长尾山寨永续的实时成交流中提取买卖双方地址，补足未上榜的普通真实交易者。
   - 采样范围固定为 **120–180 天历史窗口**，不追求全站 4.7 万账户全量拉取（遵守「不因追求数据规模而无限扩大采集范围」原则）。

---

## 四、可行性结论与进入第二阶段前的前置确认

### 可行性结论：**Conditional GO（有条件通过）**
> 经复核，Hyperliquid 官方公开接口满足零虚构真实业务分析要求，但受限于单账户 10,000 条成交硬截断、多币种手续费混杂及公开抽样偏差，必须在第二阶段强制落盘 `fact_account_data_coverage` 截断资格标记、多币种历史时点估值核对及非注册口径留存定义，方可进入第三阶段正式分析。
- **事实表**：`fact_trades`、`fact_funding`、`fact_transfers`（三张事实表均有 100% 真实官方 API 数据支撑，字段完备、可按 `tid`/`hash` 独立核对与幂等重跑）。
- **维度表**：`dim_account`、`dim_symbol`（含 56 个真实下架合约，可做合约生命周期与下架分析）、`dim_date` 全部可行。
- **四项核心业务专题**：交易量与手续费贡献（含 Maker 返佣 vs Taker 费 vs Builder Fee）、账户活跃与 Cohort 留存（排除 10k 截断户后在完整 120–180 天窗口计算）、账户交易价值与行为分层（RFM + 盈亏/Maker占比/杠杆行为）、指标异动监控与维度贡献度归因（币种/账户层级拆解）均可高质量落地。
- **可选专题（账户不活跃预测）**：分层抽样中包含充足的 150–180 天完整历史非截断账户，可在第三阶段按严格时间顺序切分训练/测试集评估其可行性（若样本量不足以稳健泛化，将诚实披露并保留基线评估）。

### 进入第二阶段前需确认的 2 项环境依赖
1. **安装 `dbt-core` 与 `dbt-duckdb`**：当前 `.venv` 尚未安装 dbt，需要您的确认后在 `.venv` 中安装 `dbt-core` 和 `dbt-duckdb` 以构建标准 `staging / intermediate / marts` dbt 项目与自动化数据质量测试。
2. **第四阶段 BI 方案选型**：建议使用 **Metabase**（或轻量本地连接方案，将 `marts` ADS 表同步至轻量 PostgreSQL 或直接通过 DuckDB 驱动接入 Metabase），您是否有偏好的 BI 工具（Metabase vs Superset）？
