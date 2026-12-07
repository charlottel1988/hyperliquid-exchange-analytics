# 数据采集与分层抽样实测报告 (`DATA_COLLECTION_REPORT.md` — Phase 2 验收修复版)

- **报告生成时间**：`2026-12-03 14:58:42 UTC`
- **抽样时间**：`2026-12-03 09:08:40 UTC` | **固定随机种子**：`SEED = 42` | **目标窗口**：`180 天`
- **实际采集账户数**：`200` 个（保留全部 200 户原始 gzip 归档，未重采）

## 1. 失败请求与账户计数差异核对（审计修复说明）
- **150 vs 151 有成交账户核对**：在 `fact_account_data_coverage` 中，`fills_api_status = COMPLETE_SUCCESS`（93 户）+ `HARD_CAP_TRUNCATED`（57 户）= **150 户**；另有 **1 户**（`0x0facac...7a0a`，`RECENT_TRADES`）在第 1 页拉回 `2,000` 笔成交后第 2 页失败，归类为 **`PARTIAL_SUCCESS`**。三者合计 **`150 + 1 = 151` 户**，与 `COUNT(DISTINCT account_address) FROM fact_trades = 151` 精确一致。
- **2 次失败请求 vs 18/19 个失败账户核对**：前次提交 `d62e1cc` 中的 `collection_run_log.json` 仅记录最后一次 100 户增量批次末段的 2 次 SSL EOF 失败请求；全量 200 户本地归档中实际存在 **19 个**至少有一个接口失败的账户（17 户 `RECENT_TRADES` 全接口 `API_FAILED` + 1 户 `RECENT_TRADES` 成交 `PARTIAL_SUCCESS` 后失败 + 1 户 `INACTIVE_30D` 仅 `ledger` 为 `API_FAILED`）。本版已将全量 19 户明细完整回填至 `collection_run_log.json` 与数仓覆盖表，绝不隐瞒历史失败记录。
- **缓存恢复与增量幂等修复**：`collect_hyperliquid.py` 已修复此前仅检查 `fills` 状态的缺陷，改为分别检查 `fills / funding / ledger` 三接口状态并支持独立失败恢复与基于 `eff_end_ms` watermark 的幂等增量合并。

## 2. 分层抽样配额与三接口独立状态矩阵

| fills_api_status | funding_api_status | ledger_api_status | n_accounts | sum_fills | sum_funding | sum_ledger |
| --- | --- | --- | --- | --- | --- | --- |
| COMPLETE_SUCCESS | COMPLETE_SUCCESS | COMPLETE_SUCCESS | 79 | 214,720.00 | 34,453.00 | 2,699.00 |
| HARD_CAP_TRUNCATED | COMPLETE_SUCCESS | COMPLETE_SUCCESS | 44 | 520,447.00 | 30,345.00 | 8,974.00 |
| NO_ACTIVITY | NO_ACTIVITY | NO_ACTIVITY | 20 | 0.0000 | 0.0000 | 0.0000 |
| API_FAILED | API_FAILED | API_FAILED | 17 | 0.0000 | 0.0000 | 0.0000 |
| NO_ACTIVITY | NO_ACTIVITY | COMPLETE_SUCCESS | 9 | 0.0000 | 0.0000 | 36.00 |
| HARD_CAP_TRUNCATED | HARD_CAP_TRUNCATED | COMPLETE_SUCCESS | 8 | 95,918.00 | 22,617.00 | 912.00 |
| COMPLETE_SUCCESS | NO_ACTIVITY | COMPLETE_SUCCESS | 8 | 1,210.00 | 0.0000 | 5,260.00 |
| COMPLETE_SUCCESS | HARD_CAP_TRUNCATED | COMPLETE_SUCCESS | 5 | 29,482.00 | 15,344.00 | 187.00 |
| HARD_CAP_TRUNCATED | NO_ACTIVITY | COMPLETE_SUCCESS | 2 | 22,554.00 | 0.0000 | 43.00 |
| NO_ACTIVITY | HARD_CAP_TRUNCATED | COMPLETE_SUCCESS | 2 | 0.0000 | 3,463.00 | 67.00 |
| HARD_CAP_TRUNCATED | HARD_CAP_TRUNCATED | NO_ACTIVITY | 1 | 10,037.00 | 1,963.00 | 0.0000 |
| COMPLETE_SUCCESS | COMPLETE_SUCCESS | NO_ACTIVITY | 1 | 3,227.00 | 300.00 | 0.0000 |
| HARD_CAP_TRUNCATED | HARD_CAP_TRUNCATED | HARD_CAP_TRUNCATED | 1 | 11,986.00 | 3,044.00 | 9,996.00 |
| HARD_CAP_TRUNCATED | COMPLETE_SUCCESS | HARD_CAP_TRUNCATED | 1 | 11,991.00 | 374.00 | 3,999.00 |
| NO_ACTIVITY | NO_ACTIVITY | API_FAILED | 1 | 0.0000 | 0.0000 | 0.0000 |
| PARTIAL_SUCCESS | API_FAILED | API_FAILED | 1 | 2,000.00 | 0.0000 | 0.0000 |

## 3. 四大核心事实表实测行数与时间覆盖范围

| fact_table | n_rows | n_accounts | min_ts_utc | max_ts_utc |
| --- | --- | --- | --- | --- |
| fact_trades | 923572 | 151 | 2026-06-06 10:01:02.095 | 2026-12-03 11:23:55.234 |
| fact_funding | 111903 | 142 | 2026-06-07 00:00:00 | 2026-12-03 10:00:00.058 |
| fact_transfers | 32173 | 159 | 2026-06-06 10:48:07.779 | 2026-12-03 10:02:13.608 |
| fact_account_data_coverage | 200 | 200 | 2026-06-06 09:08:11.307 | 2026-12-03 13:29:11.837 |

## 4. 分页边界重复检测统计
- 正向时间分页（`cur_start = max_time`）拦截并去重的真实边界重复记录：成交 **`3,350` 条**、资金费 **`4,903` 条**、资金流水 **`32` 条**。
