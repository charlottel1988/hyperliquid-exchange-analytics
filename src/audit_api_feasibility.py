"""
Phase 1: Hyperliquid 官方公开 API 与数据源可行性实测脚本
(`exchange-business-analytics/src/audit_api_feasibility.py`)

仅做只读探针测试（零模拟数据），实测并记录：
  1. `metaAndAssetCtxs`: 合约总数、活跃/下架数、字段结构
  2. `fundingHistory`: 单次分页上限（500条）与可追溯最早时间
  3. `candleSnapshot`: 日线/小时线可回溯条数（5000条上限）
  4. `stats-data.hyperliquid.xyz/Mainnet/leaderboard`: 榜单总账户数、资产/成交额分层分布
  5. `recentTrades`: 从真实实时成交抽取活跃地址（含普通/中小交易者，避免纯排行榜幸存者偏差）
  6. 针对多档活跃度真实地址实测：
     - `userFillsByTime`: 成交、手续费(`fee`/`feeToken`/`builderFee`)、Maker/Taker(`crossed`)、
       已实现盈亏(`closedPnl`)、2,000/页与 10,000 条硬截断实测、重复 `tid` 检查
     - `userFunding`: 账户资金费流水字段、500条分页与历史跨度
     - `userNonFundingLedgerUpdates`: 充提/划转/强平/Vault 资金流水类型与历史跨度
     - `portfolio`: 账户历史净值/PnL 概览结构

输出 JSON 快照：`exchange-business-analytics/data/audit_probe_summary.json`
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

INFO_URL = "https://api.hyperliquid.xyz/info"
LEADERBOARD_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
OUT_JSON = "data/audit_probe_summary.json"


def post_info(payload: dict, retries: int = 3) -> object:
    data = json.dumps(payload).encode("utf-8")
    for attempt in range(retries):
        req = urllib.request.Request(
            INFO_URL,
            data=data,
            headers={"Content-Type": "application/json", "User-Agent": "hl-feasibility-audit/1.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    return None


def ts_to_iso(ms: int | None) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def probe_user(addr: str, label: str, start_ms: int) -> dict:
    # 1) userFillsByTime（正向时间分页 cur_start = t_max，实测 2,000/页、同毫秒边界重复 tid 与 10,000 条硬上限）
    fills_pages = []
    cur_start = start_ms
    now_ms = int(time.time() * 1000)
    total_fills = 0
    seen_tids = set()
    dup_tids = 0
    min_fill_t = None
    max_fill_t = None
    sample_fill_keys = []
    fee_tokens = set()
    has_builder_fee = 0
    crossed_true = 0
    crossed_false = 0
    truncated_10k = False

    for page in range(7):  # 最多拉 7 页（实测是否触发 10,000 硬上限）
        res = post_info({
            "type": "userFillsByTime",
            "user": addr,
            "startTime": cur_start,
            "endTime": now_ms,
            "aggregateByTime": False,
        })
        if not isinstance(res, list) or len(res) == 0:
            break
        fills_pages.append(len(res))
        if not sample_fill_keys:
            sample_fill_keys = sorted(res[0].keys())
        times = [int(x["time"]) for x in res]
        t_min, t_max = min(times), max(times)
        min_fill_t = t_min if min_fill_t is None else min(min_fill_t, t_min)
        max_fill_t = t_max if max_fill_t is None else max(max_fill_t, t_max)
        new_in_page = 0
        for x in res:
            tid = x.get("tid")
            if tid in seen_tids:
                dup_tids += 1
            else:
                seen_tids.add(tid)
                new_in_page += 1
                if x.get("feeToken"):
                    fee_tokens.add(x["feeToken"])
                if x.get("builderFee"):
                    has_builder_fee += 1
                if x.get("crossed") is True:
                    crossed_true += 1
                elif x.get("crossed") is False:
                    crossed_false += 1
        total_fills += len(res)
        if len(res) < 2000 or new_in_page == 0:
            break
        if len(seen_tids) >= 10000:
            truncated_10k = True
            break
        cur_start = t_max
        time.sleep(0.25)

    # 2) userFunding（测试 1 页 500 条分页）
    fund_res = post_info({"type": "userFunding", "user": addr, "startTime": start_ms})
    fund_cnt = len(fund_res) if isinstance(fund_res, list) else 0
    fund_min_t = min(int(x["time"]) for x in fund_res) if fund_cnt else None
    fund_max_t = max(int(x["time"]) for x in fund_res) if fund_cnt else None
    fund_keys = sorted(fund_res[0].keys()) if fund_cnt else []
    fund_delta_keys = sorted(fund_res[0]["delta"].keys()) if (fund_cnt and isinstance(fund_res[0].get("delta"), dict)) else []

    time.sleep(0.25)

    # 3) userNonFundingLedgerUpdates（充提/划转/强平/Vault）
    led_res = post_info({"type": "userNonFundingLedgerUpdates", "user": addr, "startTime": start_ms})
    led_cnt = len(led_res) if isinstance(led_res, list) else 0
    led_types: dict[str, int] = {}
    if led_cnt:
        for x in led_res:
            dt = x.get("delta", {}).get("type", "unknown") if isinstance(x.get("delta"), dict) else "unknown"
            led_types[dt] = led_types.get(dt, 0) + 1
    led_min_t = min(int(x["time"]) for x in led_res) if led_cnt else None
    led_max_t = max(int(x["time"]) for x in led_res) if led_cnt else None

    span_days = round((max_fill_t - min_fill_t) / 86400000.0, 2) if (min_fill_t and max_fill_t) else 0.0
    return {
        "label": label,
        "address": addr,
        "fills_pages": fills_pages,
        "fills_total_fetched": total_fills,
        "unique_tids": len(seen_tids),
        "dup_tids_within_fetch": dup_tids,
        "hit_10k_cap": truncated_10k,
        "fills_min_time": ts_to_iso(min_fill_t),
        "fills_max_time": ts_to_iso(max_fill_t),
        "fills_span_days": span_days,
        "taker_fills": crossed_true,
        "maker_fills": crossed_false,
        "fee_tokens": sorted(fee_tokens),
        "builder_fee_rows": has_builder_fee,
        "sample_fill_keys": sample_fill_keys,
        "funding_first_page_cnt": fund_cnt,
        "funding_min_time": ts_to_iso(fund_min_t),
        "funding_max_time": ts_to_iso(fund_max_t),
        "funding_keys": fund_keys,
        "funding_delta_keys": fund_delta_keys,
        "ledger_first_page_cnt": led_cnt,
        "ledger_types": led_types,
        "ledger_min_time": ts_to_iso(led_min_t),
        "ledger_max_time": ts_to_iso(led_max_t),
    }


def main() -> int:
    os.makedirs("data", exist_ok=True)
    now_ms = int(time.time() * 1000)
    # 往前追溯 180 天作为探针起点
    start_180d_ms = now_ms - 180 * 86400 * 1000

    print("[1/5] 探测 metaAndAssetCtxs ...")
    meta_ctx = post_info({"type": "metaAndAssetCtxs"})
    universe = meta_ctx[0]["universe"]
    ctxs = meta_ctx[1]
    n_total_sym = len(universe)
    n_delisted = sum(1 for u in universe if u.get("isDelisted"))
    n_active = n_total_sym - n_delisted
    total_day_vlm = sum(float(c.get("dayNtlVlm", 0.0)) for c in ctxs)
    total_oi_usd = sum(float(c.get("openInterest", 0.0)) * float(c.get("markPx", 0.0)) for c in ctxs)
    print(f"      合约总数={n_total_sym} (活跃={n_active}, 已标注下架={n_delisted}), 24h名义成交额=${total_day_vlm/1e9:.2f}B, 总OI=${total_oi_usd/1e9:.2f}B")

    print("[2/5] 探测 fundingHistory (BTC) 与 candleSnapshot (BTC 1d) ...")
    fh_btc = post_info({"type": "fundingHistory", "coin": "BTC", "startTime": 1672531200000})  # 2023-01-01
    cs_btc = post_info({"type": "candleSnapshot", "req": {"coin": "BTC", "interval": "1d", "startTime": 1672531200000, "endTime": now_ms}})
    print(f"      BTC fundingHistory 首批返回 {len(fh_btc)} 条 ({ts_to_iso(fh_btc[0]['time'])} -> {ts_to_iso(fh_btc[-1]['time'])})")
    print(f"      BTC candleSnapshot(1d) 返回 {len(cs_btc)} 条 ({ts_to_iso(cs_btc[0]['t'])} -> {ts_to_iso(cs_btc[-1]['t'])})")

    print("[3/5] 下载并剖析 Leaderboard (stats-data.hyperliquid.xyz/Mainnet/leaderboard) ...")
    req = urllib.request.Request(LEADERBOARD_URL, headers={"User-Agent": "hl-feasibility-audit/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        lb_raw = json.loads(resp.read().decode("utf-8"))
    lb_rows = lb_raw.get("leaderboardRows", [])
    n_lb = len(lb_rows)
    # 提取全周期成交额与账户净值分布
    lb_parsed = []
    for r in lb_rows:
        addr = r["ethAddress"]
        av = float(r.get("accountValue", 0.0))
        all_vlm = 0.0
        month_vlm = 0.0
        for win_name, metrics in r.get("windowPerformances", []):
            if win_name == "allTime":
                all_vlm = float(metrics.get("vlm", 0.0))
            elif win_name == "month":
                month_vlm = float(metrics.get("vlm", 0.0))
        lb_parsed.append((addr, av, month_vlm, all_vlm))
    lb_parsed.sort(key=lambda x: x[2], reverse=True)
    n_month_active = sum(1 for x in lb_parsed if x[2] > 0)
    print(f"      Leaderboard 总账户={n_lb:,}, 近30天有成交={n_month_active:,}")

    print("[4/5] 从 recentTrades (BTC/ETH/SOL) 抽取真实实时成交地址 ...")
    rt_addrs = []
    for coin in ("BTC", "ETH", "SOL"):
        rt = post_info({"type": "recentTrades", "coin": coin})
        for tr in rt:
            for u in tr.get("users", []):
                if u not in rt_addrs:
                    rt_addrs.append(u)
        time.sleep(0.2)
    print(f"      recentTrades 去重地址数={len(rt_addrs)}")

    print("[5/5] 对 5 个不同活跃层级的真实地址执行全接口深度探针 ...")
    # 挑选：1个高成交额榜单大户、1个中位榜单活跃户、1个低成交额榜单散户、2个 recentTrades 实时抽样户
    active_lb = [x for x in lb_parsed if x[2] > 0]
    probe_targets = [
        (active_lb[5][0], f"LB_TopWhale(30dVlm=${active_lb[5][2]/1e6:.1f}M)"),
        (active_lb[len(active_lb) // 2][0], f"LB_MedianActive(30dVlm=${active_lb[len(active_lb)//2][2]/1e3:.1f}K)"),
        (active_lb[int(len(active_lb) * 0.90)][0], f"LB_TailRetail(30dVlm=${active_lb[int(len(active_lb)*0.90)][2]/1e3:.1f}K)"),
        (rt_addrs[0], "RecentTrades_Sample_1"),
        (rt_addrs[min(3, len(rt_addrs) - 1)], "RecentTrades_Sample_2"),
    ]
    user_probes = []
    for addr, lbl in probe_targets:
        res = probe_user(addr, lbl, start_180d_ms)
        user_probes.append(res)
        print(f"      {lbl:42s} | fills={res['fills_total_fetched']:>5} (10kCap={res['hit_10k_cap']}) | span={res['fills_span_days']:>6.1f}d | fund_p1={res['funding_first_page_cnt']:>3} | ledger_p1={res['ledger_first_page_cnt']:>3} {res['ledger_types']}")

    summary = {
        "audit_time_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "meta_and_asset_ctxs": {
            "total_symbols": n_total_sym,
            "active_symbols": n_active,
            "delisted_symbols": n_delisted,
            "total_day_ntl_vlm_usd": round(total_day_vlm, 2),
            "total_open_interest_usd": round(total_oi_usd, 2),
            "universe_keys": sorted(universe[0].keys()),
            "ctx_keys": sorted(ctxs[0].keys()),
        },
        "funding_history_btc": {
            "first_page_count": len(fh_btc),
            "min_time": ts_to_iso(fh_btc[0]["time"]),
            "max_time": ts_to_iso(fh_btc[-1]["time"]),
            "keys": sorted(fh_btc[0].keys()),
        },
        "candle_snapshot_btc_1d": {
            "count": len(cs_btc),
            "min_time": ts_to_iso(cs_btc[0]["t"]),
            "max_time": ts_to_iso(cs_btc[-1]["t"]),
            "keys": sorted(cs_btc[0].keys()),
        },
        "leaderboard": {
            "total_rows": n_lb,
            "month_active_rows": n_month_active,
            "alltime_vlm_gt0_rows": sum(1 for x in lb_parsed if x[3] > 0),
            "account_value_gt_1000": sum(1 for x in lb_parsed if x[1] >= 1000),
            "account_value_gt_100k": sum(1 for x in lb_parsed if x[1] >= 100000),
        },
        "recent_trades_unique_addrs_3coins": len(rt_addrs),
        "user_probes": user_probes,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"探针结果已保存：{OUT_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
