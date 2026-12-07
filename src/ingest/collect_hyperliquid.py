"""
Phase 2: Hyperliquid 生产级分层抽样与幂等增量采集器
(`exchange-business-analytics/src/ingest/collect_hyperliquid.py`)

核心特性：
  1. 固定随机种子分层抽样（200 账户目标：HIGH_VOL 20 / MID_VOL 40 / LOW_VOL 60 / INACTIVE_30D 40 / RECENT_TRADES 40；
     支持 `--mode pilot` 先跑 20 账户试运行，且 pilot 20 户严格为 full 200 户前缀，支持无缝断点续跑）。
  2. 加权限流（Hyperliquid weight 预算控制）+ 指数退避重试 + 原始响应 gzip 归档 + 断点恢复。
  3. 正向时间分页（cur_start = max_time）+ 边界重复检测 + 无进展终止保护（no-progress guard）。
  4. 按接口分别记录覆盖率与完整性（`raw_account_coverage.parquet`），区分真实无活动 / 采集失败 / 10k 硬截断。
  5. 同步采集 `metaAndAssetCtxs`、`spotMetaAndAssetCtxs` 与历史日线价格（`candleSnapshot` 1d）用于非 USDC 手续费的
     历史时点美元估值（无法估值者保留 NULL，绝不使用未经说明的替代价格）。

用法：
  .venv/bin/python src/ingest/collect_hyperliquid.py --mode pilot
  .venv/bin/python src/ingest/collect_hyperliquid.py --mode full
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone

import pandas as pd

INFO_URL = "https://api.hyperliquid.xyz/info"
LEADERBOARD_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"

RAW_DIR = "data/raw"
RAW_API_DIR = "data/raw/raw_api"
RAW_ACC_DIR = "data/raw/raw_api/accounts"
PARQUET_DIR = "data/parquet"
CHECKPOINT_PATH = "data/raw/checkpoints/progress.json"
MANIFEST_PATH = "data/raw/sampling_manifest.json"
RUN_LOG_PATH = "data/raw/collection_run_log.json"

SEED = 42
TARGET_DAYS = 180
MAX_FILLS_CAP = 10000
MAX_LEDGER_PAGES = 2    # 最多 4,000 条非资金费流水（单账户安全上限）
MAX_FUNDING_PAGES = 4   # 最多 2,000 条小时资金费（单账户安全上限）

RECENT_TRADES_COINS = [
    "BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "SUI", "ARB",
    "AVAX", "LINK", "LTC", "AAVE", "OP", "UNI", "NEAR", "APT",
]


class WeightedRateLimiter:
    """基于滑动 60 秒窗口的 Hyperliquid 加权限流器（官方上限 1200/min，安全水位 1100/min）。"""
    def __init__(self, max_weight_per_min: int = 1100):
        self.max_weight = max_weight_per_min
        self.events: deque[tuple[float, int]] = deque()
        self.total_requests = 0
        self.total_weight = 0

    def acquire(self, weight: int) -> None:
        now = time.monotonic()
        while self.events and now - self.events[0][0] >= 60.0:
            self.events.popleft()
        cur_w = sum(w for _, w in self.events)
        if cur_w + weight > self.max_weight and self.events:
            sleep_s = max(0.2, 60.2 - (now - self.events[0][0]))
            time.sleep(sleep_s)
            now = time.monotonic()
            while self.events and now - self.events[0][0] >= 60.0:
                self.events.popleft()
        self.events.append((time.monotonic(), weight))
        self.total_requests += 1
        self.total_weight += weight


class HyperliquidClient:
    def __init__(self, limiter: WeightedRateLimiter):
        self.limiter = limiter
        self.failed_requests: list[dict] = []
        self.retry_count = 0

    def post_info(self, payload: dict, base_weight: int = 20, max_retries: int = 5) -> object:
        data = json.dumps(payload).encode("utf-8")
        for attempt in range(max_retries):
            self.limiter.acquire(base_weight)
            req = urllib.request.Request(
                INFO_URL,
                data=data,
                headers={"Content-Type": "application/json", "User-Agent": "hl-biz-analytics/1.0"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    # 追加返回条数对应的额外权重记账
                    if isinstance(res, list) and len(res) >= 20:
                        extra = len(res) // 20
                        self.limiter.events.append((time.monotonic(), extra))
                        self.limiter.total_weight += extra
                    return res
            except urllib.error.HTTPError as e:
                self.retry_count += 1
                backoff = (2.0 ** attempt) + random.uniform(0.2, 0.8)
                if e.code == 429:
                    backoff = max(backoff, 5.0 * (attempt + 1))
                if attempt == max_retries - 1:
                    self.failed_requests.append({
                        "type": payload.get("type"), "user": payload.get("user"),
                        "coin": payload.get("coin"), "error": f"HTTP {e.code}",
                        "time_utc": datetime.now(timezone.utc).isoformat(),
                    })
                    raise
                time.sleep(backoff)
            except Exception as e:
                self.retry_count += 1
                backoff = (1.5 ** attempt) + random.uniform(0.2, 0.6)
                if attempt == max_retries - 1:
                    self.failed_requests.append({
                        "type": payload.get("type"), "user": payload.get("user"),
                        "coin": payload.get("coin"), "error": repr(e),
                        "time_utc": datetime.now(timezone.utc).isoformat(),
                    })
                    raise
                time.sleep(backoff)
        return None


def fetch_or_load_json(path: str, fetcher) -> object:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    obj = fetcher()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    return obj


def build_stratified_sample(client: HyperliquidClient, active_perp_names: set[str]) -> dict:
    """确定性构建 200 账户分层抽样名单（固定 SEED=42）；若已存在则直接复用确保幂等。"""
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            return json.load(f)

    lb_cache = os.path.join(RAW_API_DIR, "leaderboard_raw.json")
    def _dl_lb():
        req = urllib.request.Request(LEADERBOARD_URL, headers={"User-Agent": "hl-biz-analytics/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))

    lb_raw = fetch_or_load_json(lb_cache, _dl_lb)
    lb_rows = lb_raw.get("leaderboardRows", [])

    parsed = []
    for r in lb_rows:
        addr = r["ethAddress"].lower()
        av = float(r.get("accountValue", 0.0))
        wins = {w: m for w, m in r.get("windowPerformances", [])}
        m_vlm = float(wins.get("month", {}).get("vlm", 0.0))
        m_pnl = float(wins.get("month", {}).get("pnl", 0.0))
        a_vlm = float(wins.get("allTime", {}).get("vlm", 0.0))
        a_pnl = float(wins.get("allTime", {}).get("pnl", 0.0))
        parsed.append({
            "account_address": addr,
            "snapshot_account_value_usd": av,
            "snapshot_30d_vlm_usd": m_vlm,
            "snapshot_30d_pnl_usd": m_pnl,
            "snapshot_alltime_vlm_usd": a_vlm,
            "snapshot_alltime_pnl_usd": a_pnl,
        })

    active = sorted([x for x in parsed if x["snapshot_30d_vlm_usd"] > 0], key=lambda x: x["snapshot_30d_vlm_usd"], reverse=True)
    inactive_30d = [x for x in parsed if x["snapshot_30d_vlm_usd"] == 0 and x["snapshot_alltime_vlm_usd"] > 0]

    n_act = len(active)
    cut_p95 = max(1, int(n_act * 0.05))
    cut_p50 = max(cut_p95 + 1, int(n_act * 0.50))

    pool_high = active[:cut_p95]
    pool_mid = active[cut_p95:cut_p50]
    pool_low = active[cut_p50:]

    rng = random.Random(SEED)
    quotas = {"HIGH_VOL": 20, "MID_VOL": 40, "LOW_VOL": 60, "INACTIVE_30D": 40, "RECENT_TRADES": 40}

    selected: list[dict] = []
    used_addrs: set[str] = set()

    def _pick(pool: list[dict], k: int, stratum: str, source: str, rule: str):
        shuffled = list(pool)
        rng.shuffle(shuffled)
        picked = 0
        for row in shuffled:
            if row["account_address"] in used_addrs:
                continue
            used_addrs.add(row["account_address"])
            rec = dict(row)
            rec["sampling_stratum"] = stratum
            rec["account_source"] = source
            rec["sampling_rule"] = rule
            rec["overlap_with_leaderboard"] = False
            selected.append(rec)
            picked += 1
            if picked >= k:
                break
        return picked

    p_high = _pick(pool_high, quotas["HIGH_VOL"], "HIGH_VOL", "leaderboard", "30d_vlm > 0, top 5% (P95-P100)")
    p_mid = _pick(pool_mid, quotas["MID_VOL"], "MID_VOL", "leaderboard", "30d_vlm > 0, P50-P95")
    p_low = _pick(pool_low, quotas["LOW_VOL"], "LOW_VOL", "leaderboard", "30d_vlm > 0, P0-P50")
    p_inact = _pick(inactive_30d, quotas["INACTIVE_30D"], "INACTIVE_30D", "leaderboard", "30d_vlm == 0 & allTime_vlm > 0")

    # B 层：从多个币种 recentTrades 实时抽样补充非榜单/普通实时活跃户
    lb_lookup = {x["account_address"]: x for x in parsed}
    rt_candidates = []
    rt_seen = set()
    rt_overlap_skipped = 0
    coins_to_probe = [c for c in RECENT_TRADES_COINS if c in active_perp_names]
    for coin in coins_to_probe:
        trades = client.post_info({"type": "recentTrades", "coin": coin}, base_weight=20)
        if not isinstance(trades, list):
            continue
        for tr in trades:
            for u in tr.get("users", []):
                addr = u.lower()
                if addr in rt_seen:
                    continue
                rt_seen.add(addr)
                rt_candidates.append(addr)
        if len(rt_candidates) >= 120:
            break

    rng.shuffle(rt_candidates)
    p_rt = 0
    for addr in rt_candidates:
        if addr in used_addrs:
            rt_overlap_skipped += 1
            continue
        used_addrs.add(addr)
        lb_info = lb_lookup.get(addr)
        selected.append({
            "account_address": addr,
            "snapshot_account_value_usd": lb_info["snapshot_account_value_usd"] if lb_info else None,
            "snapshot_30d_vlm_usd": lb_info["snapshot_30d_vlm_usd"] if lb_info else None,
            "snapshot_30d_pnl_usd": lb_info["snapshot_30d_pnl_usd"] if lb_info else None,
            "snapshot_alltime_vlm_usd": lb_info["snapshot_alltime_vlm_usd"] if lb_info else None,
            "snapshot_alltime_pnl_usd": lb_info["snapshot_alltime_pnl_usd"] if lb_info else None,
            "sampling_stratum": "RECENT_TRADES",
            "account_source": "recent_trades",
            "sampling_rule": "live recentTrades across top/mid perp coins, deduplicated against leaderboard strata",
            "overlap_with_leaderboard": lb_info is not None,
        })
        p_rt += 1
        if p_rt >= quotas["RECENT_TRADES"]:
            break

    # 按分层内顺序标记 pilot_flag（每层前 10% = 2/4/6/4/4 共 20 户），保证 pilot 是 full 的严格子集
    pilot_quotas = {"HIGH_VOL": 2, "MID_VOL": 4, "LOW_VOL": 6, "INACTIVE_30D": 4, "RECENT_TRADES": 4}
    stratum_seen = {k: 0 for k in pilot_quotas}
    for row in selected:
        st = row["sampling_stratum"]
        row["in_pilot_20"] = stratum_seen[st] < pilot_quotas[st]
        stratum_seen[st] += 1

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    manifest = {
        "sampling_time_utc": now_iso,
        "random_seed": SEED,
        "target_window_days": TARGET_DAYS,
        "leaderboard_total_accounts": len(parsed),
        "leaderboard_30d_active_accounts": n_act,
        "leaderboard_inactive_30d_accounts": len(inactive_30d),
        "recent_trades_unique_discovered": len(rt_candidates),
        "recent_trades_overlap_skipped": rt_overlap_skipped,
        "quotas_requested": quotas,
        "quotas_actual": {
            "HIGH_VOL": p_high, "MID_VOL": p_mid, "LOW_VOL": p_low,
            "INACTIVE_30D": p_inact, "RECENT_TRADES": p_rt,
        },
        "total_selected": len(selected),
        "accounts": selected,
    }
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    return manifest


def paginate_endpoint(
    client: HyperliquidClient,
    ep_type: str,
    addr: str,
    start_ms: int,
    end_ms: int,
    page_size: int,
    max_pages: int,
    pk_fn,
    hard_cap_rows: int | None = None,
) -> tuple[list[dict], dict]:
    """通用正向时间分页器：支持边界重复检测、无进展终止与截断判定。"""
    cur_start = start_ms
    seen_pks: set = set()
    rows_dedup: list[dict] = []
    raw_count = 0
    dup_count = 0
    pages = 0
    no_progress_stop = False
    hit_cap = False
    api_status = "OK"

    try:
        for _ in range(max_pages):
            payload = {"type": ep_type, "user": addr, "startTime": cur_start, "endTime": end_ms}
            if ep_type == "userFillsByTime":
                payload["aggregateByTime"] = False
            res = client.post_info(payload, base_weight=20)
            pages += 1
            if not isinstance(res, list) or len(res) == 0:
                break
            raw_count += len(res)
            new_in_page = 0
            max_t = cur_start
            for item in res:
                t = int(item.get("time", 0))
                if t > max_t:
                    max_t = t
                pk = pk_fn(item)
                if pk in seen_pks:
                    dup_count += 1
                else:
                    seen_pks.add(pk)
                    rows_dedup.append(item)
                    new_in_page += 1
            if hard_cap_rows and len(rows_dedup) >= hard_cap_rows:
                hit_cap = True
                break
            if len(res) < page_size:
                break
            if new_in_page == 0 or max_t < cur_start:
                no_progress_stop = True
                break
            if max_t == cur_start:
                # 整页全部落在同一毫秒 -> 向前推进 1ms 避免死循环并标记
                cur_start = max_t + 1
            else:
                cur_start = max_t
        else:
            # 触达 max_pages 安全上限
            hit_cap = True
    except Exception:
        api_status = "API_FAILED"

    if api_status == "OK" and len(rows_dedup) == 0:
        api_status = "NO_ACTIVITY"

    times = [int(x["time"]) for x in rows_dedup if x.get("time") is not None]
    eff_min = min(times) if times else None
    eff_max = max(times) if times else None

    meta = {
        "api_status": api_status,
        "pages_fetched": pages,
        "raw_rows": raw_count,
        "unique_rows": len(rows_dedup),
        "dup_rows": dup_count,
        "hit_cap": hit_cap,
        "no_progress_stop": no_progress_stop,
        "eff_start_ms": eff_min,
        "eff_end_ms": eff_max,
    }
    return rows_dedup, meta


def collect_account(
    client: HyperliquidClient,
    addr: str,
    start_ms: int,
    end_ms: int,
    incremental: bool = False,
) -> dict:
    """
    采集单个账户的成交、资金费、非资金费资金流水，并归档为 gzip JSON。
    Phase 2 修复：
      - 分别检查 fills / funding / ledger 三个接口状态，支持任一接口独立失败恢复（不再仅检查 fills）。
      - 支持基于固定窗口与接口级 watermark（eff_end_ms）的幂等增量更新与主键去重合并。
    """
    arch_path = os.path.join(RAW_ACC_DIR, f"{addr}.json.gz")
    cached = None
    if os.path.exists(arch_path):
        with gzip.open(arch_path, "rt", encoding="utf-8") as f:
            cached = json.load(f)

    def _merge_dedup(old_rows: list[dict], new_rows: list[dict], pk_fn) -> tuple[list[dict], int]:
        seen = {}
        dups = 0
        for r in old_rows:
            seen[pk_fn(r)] = r
        for r in new_rows:
            k = pk_fn(r)
            if k in seen:
                dups += 1
            else:
                seen[k] = r
        merged = sorted(seen.values(), key=lambda x: int(x.get("time", 0)))
        return merged, dups

    def _sync_endpoint(ep_type: str, key: str, meta_key: str, page_size: int, max_pages: int, pk_fn, hard_cap: int | None):
        if cached is not None:
            old_meta = cached.get(meta_key, {})
            old_status = old_meta.get("api_status")
            old_rows = cached.get(key, [])
            if old_status not in ("API_FAILED", "PARTIAL_SUCCESS"):
                if not incremental:
                    return old_rows, old_meta
                wm = old_meta.get("eff_end_ms")
                inc_start = max(start_ms, int(wm)) if wm else start_ms
                if inc_start >= end_ms:
                    return old_rows, old_meta
                new_rows, new_meta = paginate_endpoint(
                    client, ep_type, addr, inc_start, end_ms,
                    page_size=page_size, max_pages=max_pages, pk_fn=pk_fn, hard_cap_rows=hard_cap,
                )
                merged, merge_dups = _merge_dedup(old_rows, new_rows, pk_fn)
                times = [int(x["time"]) for x in merged if x.get("time") is not None]
                comb_meta = dict(new_meta)
                comb_meta["unique_rows"] = len(merged)
                comb_meta["dup_rows"] = int(old_meta.get("dup_rows", 0)) + int(new_meta.get("dup_rows", 0)) + merge_dups
                comb_meta["eff_start_ms"] = min(times) if times else old_meta.get("eff_start_ms")
                comb_meta["eff_end_ms"] = max(times) if times else old_meta.get("eff_end_ms")
                return merged, comb_meta
        return paginate_endpoint(
            client, ep_type, addr, start_ms, end_ms,
            page_size=page_size, max_pages=max_pages, pk_fn=pk_fn, hard_cap_rows=hard_cap,
        )

    fills_pk = lambda x: (x.get("tid"), x.get("oid"), x.get("time"), x.get("coin"))
    fund_pk = lambda x: (x.get("time"), x.get("hash"), (x.get("delta") or {}).get("coin"))
    led_pk = lambda x: (x.get("time"), x.get("hash"), (x.get("delta") or {}).get("type"), str((x.get("delta") or {}).get("usdc")))

    fills, fills_meta = _sync_endpoint("userFillsByTime", "fills", "fills_meta", 2000, 5, fills_pk, MAX_FILLS_CAP)
    funding, funding_meta = _sync_endpoint("userFunding", "funding", "funding_meta", 500, MAX_FUNDING_PAGES, fund_pk, None)
    ledger, ledger_meta = _sync_endpoint("userNonFundingLedgerUpdates", "ledger", "ledger_meta", 2000, MAX_LEDGER_PAGES, led_pk, None)

    is_fill_truncated = bool(fills_meta["hit_cap"] or fills_meta["unique_rows"] >= 9900)

    bundle = {
        "account_address": addr,
        "requested_start_ms": start_ms,
        "requested_end_ms": end_ms,
        "collected_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "is_fill_truncated": is_fill_truncated,
        "fills_meta": fills_meta,
        "funding_meta": funding_meta,
        "ledger_meta": ledger_meta,
        "fills": fills,
        "funding": funding,
        "ledger": ledger,
    }
    with gzip.open(arch_path, "wt", encoding="utf-8") as f:
        json.dump(bundle, f)
    return bundle


def export_parquet_tables(
    client: HyperliquidClient,
    manifest: dict,
    bundles: list[dict],
    meta_ctx: list,
    spot_meta_ctx: list,
    start_ms: int,
    end_ms: int,
) -> dict:
    """将全部原始归档标准化为 Parquet ODS 层表，同时采集非 USDC 手续费币种的历史日线估值表。"""
    # 1) raw_accounts.parquet
    acc_df = pd.DataFrame(manifest["accounts"])
    acc_df["sampling_time_utc"] = manifest["sampling_time_utc"]
    acc_df["random_seed"] = manifest["random_seed"]
    acc_df.to_parquet(os.path.join(PARQUET_DIR, "raw_accounts.parquet"), index=False)

    # 2) raw_symbols.parquet (Perp) & raw_spot_tokens.parquet (Spot)
    perp_uni, perp_ctxs = meta_ctx[0]["universe"], meta_ctx[1]
    sym_rows = []
    perp_names = set()
    for u, c in zip(perp_uni, perp_ctxs):
        perp_names.add(u["name"])
        sym_rows.append({
            "symbol": u["name"],
            "market_type": "PERP",
            "sz_decimals": int(u.get("szDecimals", 0)),
            "max_leverage": int(u.get("maxLeverage", 0)),
            "margin_table_id": int(u.get("marginTableId", 0)) if u.get("marginTableId") is not None else None,
            "is_delisted": bool(u.get("isDelisted", False)),
            "snapshot_mark_px": float(c.get("markPx") or 0.0),
            "snapshot_oracle_px": float(c.get("oraclePx") or 0.0),
            "snapshot_funding_1h": float(c.get("funding") or 0.0),
            "snapshot_open_interest": float(c.get("openInterest") or 0.0),
            "snapshot_day_ntl_vlm_usd": float(c.get("dayNtlVlm") or 0.0),
        })
    pd.DataFrame(sym_rows).to_parquet(os.path.join(PARQUET_DIR, "raw_symbols.parquet"), index=False)

    spot_tokens = spot_meta_ctx[0].get("tokens", [])
    spot_uni = spot_meta_ctx[0].get("universe", [])
    spot_ctxs = spot_meta_ctx[1]
    tok_by_idx = {int(t["index"]): t["name"] for t in spot_tokens}
    spot_rows = []
    for idx_u, u in enumerate(spot_uni):
        toks = u.get("tokens", [])
        base_tok = tok_by_idx.get(toks[0]) if len(toks) >= 1 else None
        quote_tok = tok_by_idx.get(toks[1]) if len(toks) >= 2 else None
        c = spot_ctxs[idx_u] if idx_u < len(spot_ctxs) else {}
        spot_rows.append({
            "spot_coin_id": u.get("name"),
            "base_token": base_tok,
            "quote_token": quote_tok,
            "is_canonical": bool(u.get("isCanonical", False)),
            "snapshot_mark_px": float(c.get("markPx") or 0.0) if c else None,
            "snapshot_day_ntl_vlm_usd": float(c.get("dayNtlVlm") or 0.0) if c else None,
        })
    pd.DataFrame(spot_rows).to_parquet(os.path.join(PARQUET_DIR, "raw_spot_tokens.parquet"), index=False)

    # 3) 展平 raw_trades / raw_funding / raw_transfers / raw_account_coverage
    trade_rows, fund_rows, transfer_rows, cov_rows = [], [], [], []
    observed_fee_tokens: set[str] = set()

    for b in bundles:
        addr = b["account_address"]
        fm, fnm, lm = b["fills_meta"], b["funding_meta"], b["ledger_meta"]
        span_d = round((fm["eff_end_ms"] - fm["eff_start_ms"]) / 86400000.0, 2) if (fm["eff_start_ms"] and fm["eff_end_ms"]) else 0.0
        cov_rows.append({
            "account_address": addr,
            "requested_start_ms": b["requested_start_ms"],
            "requested_end_ms": b["requested_end_ms"],
            "collected_at_utc": b["collected_at_utc"],
            "fills_api_status": fm["api_status"],
            "fills_pages": fm["pages_fetched"],
            "fills_raw_rows": fm["raw_rows"],
            "fills_unique_rows": fm["unique_rows"],
            "fills_dup_rows": fm["dup_rows"],
            "fills_eff_start_ms": fm["eff_start_ms"],
            "fills_eff_end_ms": fm["eff_end_ms"],
            "fills_eff_span_days": span_d,
            "fills_no_progress_stop": fm["no_progress_stop"],
            "is_fill_truncated": b["is_fill_truncated"],
            "funding_api_status": fnm["api_status"],
            "funding_pages": fnm["pages_fetched"],
            "funding_raw_rows": fnm["raw_rows"],
            "funding_unique_rows": fnm["unique_rows"],
            "funding_dup_rows": fnm["dup_rows"],
            "funding_eff_start_ms": fnm["eff_start_ms"],
            "funding_eff_end_ms": fnm["eff_end_ms"],
            "funding_hit_cap": fnm["hit_cap"],
            "ledger_api_status": lm["api_status"],
            "ledger_pages": lm["pages_fetched"],
            "ledger_raw_rows": lm["raw_rows"],
            "ledger_unique_rows": lm["unique_rows"],
            "ledger_dup_rows": lm["dup_rows"],
            "ledger_eff_start_ms": lm["eff_start_ms"],
            "ledger_eff_end_ms": lm["eff_end_ms"],
            "ledger_hit_cap": lm["hit_cap"],
        })

        for x in b["fills"]:
            ftok = x.get("feeToken")
            if ftok:
                observed_fee_tokens.add(ftok)
            trade_rows.append({
                "account_address": addr,
                "tid": int(x["tid"]) if x.get("tid") is not None else None,
                "oid": int(x["oid"]) if x.get("oid") is not None else None,
                "tx_hash": x.get("hash"),
                "time_ms": int(x["time"]),
                "coin": x.get("coin"),
                "side": x.get("side"),
                "dir": x.get("dir"),
                "px": float(x.get("px") or 0.0),
                "sz": float(x.get("sz") or 0.0),
                "start_position": float(x.get("startPosition") or 0.0),
                "closed_pnl": float(x.get("closedPnl") or 0.0),
                "crossed": bool(x.get("crossed")) if x.get("crossed") is not None else None,
                "fee": float(x.get("fee") or 0.0),
                "fee_token": ftok,
                "builder_fee": float(x["builderFee"]) if x.get("builderFee") is not None else 0.0,
                "has_builder_fee": x.get("builderFee") is not None,
                "twap_id": str(x["twapId"]) if x.get("twapId") is not None else None,
            })

        for x in b["funding"]:
            d = x.get("delta") or {}
            fund_rows.append({
                "account_address": addr,
                "time_ms": int(x["time"]),
                "tx_hash": x.get("hash"),
                "coin": d.get("coin"),
                "usdc_amount": float(d.get("usdc") or 0.0),
                "szi": float(d.get("szi") or 0.0),
                "funding_rate": float(d.get("fundingRate") or 0.0),
                "n_samples": int(d.get("nSamples")) if d.get("nSamples") is not None else None,
            })

        for x in b["ledger"]:
            d = x.get("delta") or {}
            ltype = d.get("type", "unknown")
            # 不同 ledger type 的金额字段名可能为 usdc 或 amount（如 spotTransfer/send）
            raw_amt = d.get("usdc") if d.get("usdc") is not None else d.get("amount")
            raw_tok = "USDC" if d.get("usdc") is not None else d.get("token")
            transfer_rows.append({
                "account_address": addr,
                "time_ms": int(x["time"]),
                "tx_hash": x.get("hash"),
                "ledger_type": ltype,
                "raw_amount": float(raw_amt) if raw_amt is not None else None,
                "raw_token": raw_tok,
                "fee_native": float(d.get("fee")) if d.get("fee") is not None else 0.0,
                "source_address": d.get("user") or d.get("source"),
                "destination_address": d.get("destination") or d.get("vault"),
                "delta_json": json.dumps(d, sort_keys=True),
            })

    pd.DataFrame(cov_rows).to_parquet(os.path.join(PARQUET_DIR, "raw_account_coverage.parquet"), index=False)
    pd.DataFrame(trade_rows).to_parquet(os.path.join(PARQUET_DIR, "raw_trades.parquet"), index=False)
    pd.DataFrame(fund_rows).to_parquet(os.path.join(PARQUET_DIR, "raw_funding.parquet"), index=False)
    pd.DataFrame(transfer_rows).to_parquet(os.path.join(PARQUET_DIR, "raw_transfers.parquet"), index=False)

    # 4) 采集历史日线价格用于非 USDC 手续费历史时点估值（只用真实 Hyperliquid candleSnapshot，绝不捏造）
    price_coins = {"BTC", "ETH", "SOL", "HYPE"}
    # 尝试映射观测到的非 USDC feeToken 到永续/现货 K 线代码（如 USOL -> SOL, UBTC -> BTC, UETH -> ETH, HYPE -> HYPE）
    token_to_candle_coin: dict[str, str] = {}
    for ft in observed_fee_tokens:
        if ft in ("USDC", "USDT", "USDH"):
            continue
        if ft in perp_names:
            token_to_candle_coin[ft] = ft
            price_coins.add(ft)
        elif ft.startswith("U") and ft[1:] in perp_names:
            token_to_candle_coin[ft] = ft[1:]
            price_coins.add(ft[1:])

    price_rows = []
    for c_name in sorted(price_coins):
        c_cache = os.path.join(RAW_API_DIR, f"candle_1d_{c_name}.json")
        candles = fetch_or_load_json(
            c_cache,
            lambda cn=c_name: client.post_info({
                "type": "candleSnapshot",
                "req": {"coin": cn, "interval": "1d", "startTime": start_ms - 7 * 86400 * 1000, "endTime": end_ms},
            }, base_weight=20),
        )
        if not isinstance(candles, list):
            continue
        for cd in candles:
            price_rows.append({
                "price_coin": c_name,
                "date_utc": datetime.fromtimestamp(int(cd["t"]) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d"),
                "open_px": float(cd["o"]),
                "close_px": float(cd["c"]),
                "high_px": float(cd["h"]),
                "low_px": float(cd["l"]),
                "volume_base": float(cd["v"]),
                "n_trades": int(cd["n"]),
            })
    pd.DataFrame(price_rows).to_parquet(os.path.join(PARQUET_DIR, "raw_daily_prices.parquet"), index=False)

    return {
        "n_accounts_collected": len(bundles),
        "raw_trades_rows": len(trade_rows),
        "raw_funding_rows": len(fund_rows),
        "raw_transfers_rows": len(transfer_rows),
        "raw_symbols_rows": len(sym_rows),
        "raw_spot_tokens_rows": len(spot_rows),
        "raw_daily_prices_rows": len(price_rows),
        "observed_fee_tokens": sorted(observed_fee_tokens),
        "mapped_fee_token_candles": token_to_candle_coin,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    parser.add_argument("--target-n", type=int, default=200, help="按原始 10/20/30/20/20 分层比例截取的目标账户数")
    args = parser.parse_args()

    for d in (RAW_DIR, RAW_API_DIR, RAW_ACC_DIR, PARQUET_DIR, os.path.dirname(CHECKPOINT_PATH)):
        os.makedirs(d, exist_ok=True)

    t0 = time.time()
    limiter = WeightedRateLimiter(max_weight_per_min=1100)
    client = HyperliquidClient(limiter)

    now_ms = int(time.time() * 1000)
    start_ms = now_ms - TARGET_DAYS * 86400 * 1000

    print("[1/4] 获取市场与现货元数据 (metaAndAssetCtxs / spotMetaAndAssetCtxs) ...", flush=True)
    meta_ctx = fetch_or_load_json(
        os.path.join(RAW_API_DIR, "meta_and_ctxs.json"),
        lambda: client.post_info({"type": "metaAndAssetCtxs"}, base_weight=20),
    )
    spot_meta_ctx = fetch_or_load_json(
        os.path.join(RAW_API_DIR, "spot_meta_and_ctxs.json"),
        lambda: client.post_info({"type": "spotMetaAndAssetCtxs"}, base_weight=20),
    )
    active_perps = {u["name"] for u in meta_ctx[0]["universe"] if not u.get("isDelisted")}

    print("[2/4] 构建/加载 200 账户分层抽样清单 (SEED=42) ...", flush=True)
    manifest = build_stratified_sample(client, active_perps)
    if args.mode == "pilot":
        targets = [a for a in manifest["accounts"] if a["in_pilot_20"]]
    elif args.target_n < 200:
        scale = args.target_n / 200.0
        sub_quotas = {k: max(1, int(round(v * scale))) for k, v in manifest["quotas_requested"].items()}
        seen_st = {k: 0 for k in sub_quotas}
        targets = []
        for a in manifest["accounts"]:
            st = a["sampling_stratum"]
            if seen_st[st] < sub_quotas[st]:
                targets.append(a)
                seen_st[st] += 1
    else:
        targets = list(manifest["accounts"])
    print(f"      模式={args.mode} | 目标账户数={len(targets)} | 总清单={manifest['total_selected']} | 抽样配额={manifest['quotas_actual']}", flush=True)

    print(f"[3/4] 开始采集 {len(targets)} 个真实账户（支持断点续跑与原始 gzip 归档）...", flush=True)
    bundles = []
    n_trunc = 0
    for idx, acc in enumerate(targets, 1):
        addr = acc["account_address"]
        b = collect_account(client, addr, start_ms, now_ms)
        bundles.append(b)
        if b["is_fill_truncated"]:
            n_trunc += 1
        if idx % 5 == 0 or idx == len(targets):
            elapsed = time.time() - t0
            print(
                f"      [{idx:>3}/{len(targets)}] {acc['sampling_stratum']:13s} | "
                f"fills={b['fills_meta']['unique_rows']:>5} (dup={b['fills_meta']['dup_rows']:>3}, trunc={b['is_fill_truncated']}) | "
                f"fund={b['funding_meta']['unique_rows']:>4} | ledger={b['ledger_meta']['unique_rows']:>4} | "
                f"req={limiter.total_requests} elapsed={elapsed:.1f}s",
                flush=True,
            )

    print("[4/4] 导出标准化 Parquet ODS 文件并采集非 USDC 手续费历史日线价格 ...")
    stats = export_parquet_tables(client, manifest, bundles, meta_ctx, spot_meta_ctx, start_ms, now_ms)
    elapsed_total = round(time.time() - t0, 2)

    run_log = {
        "mode": args.mode,
        "completed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "elapsed_seconds": elapsed_total,
        "total_api_requests": limiter.total_requests,
        "total_api_weight": limiter.total_weight,
        "retry_count": client.retry_count,
        "failed_requests_count": len(client.failed_requests),
        "failed_requests": client.failed_requests,
        "truncated_accounts_count": n_trunc,
        "truncated_accounts_pct": round(100.0 * n_trunc / max(len(bundles), 1), 2),
        "export_stats": stats,
    }
    with open(RUN_LOG_PATH, "w", encoding="utf-8") as f:
        json.dump(run_log, f, indent=2, ensure_ascii=False)

    print(f"采集完成 ({args.mode})！耗时 {elapsed_total}s | 截断账户 {n_trunc}/{len(bundles)} ({run_log['truncated_accounts_pct']}%) | 失败请求 {len(client.failed_requests)}")
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
