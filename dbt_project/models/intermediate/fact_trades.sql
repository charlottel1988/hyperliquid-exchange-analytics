WITH trades AS (
    SELECT * FROM {{ ref('stg_trades') }}
),
prices AS (
    SELECT * FROM {{ ref('stg_daily_prices') }}
),
priced AS (
    SELECT
        t.*,
        CASE
            WHEN t.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN t.fee_token
            WHEN t.fee_token LIKE 'U%' AND LENGTH(t.fee_token) > 3 THEN SUBSTRING(t.fee_token, 2)
            ELSE t.fee_token
        END AS valuation_coin_key
    FROM trades t
),
valued AS (
    SELECT
        p.trade_pk,
        p.account_address,
        p.tid,
        p.oid,
        p.tx_hash,
        p.time_ms,
        p.trade_ts_utc,
        p.trade_date_utc,
        p.symbol_key,
        p.display_symbol,
        p.market_type,
        p.raw_quote_token,
        p.side,
        p.trade_dir,
        p.price,
        p.size_base,
        -- 账户侧原始报价币种名义金额（区别于交易所双边撮合市场成交额）
        p.raw_notional_quote,
        -- 仅对已核实或明确抵押稳定币报价市场写入 notional_usd；明确区分原生永续/现货元数据核实 vs HIP-3 抵押币推断；未核实市场保持 NULL
        CASE
            WHEN p.raw_quote_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN p.raw_notional_quote
            ELSE NULL
        END AS notional_usd,
        CASE
            WHEN p.market_type = 'PERP' AND p.raw_quote_token = 'USDC' THEN 'VERIFIED_NATIVE_PERP_USDC'
            WHEN p.market_type = 'SPOT' AND p.raw_quote_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN 'VERIFIED_SPOT_META_STABLECOIN'
            WHEN p.market_type = 'PERP_HIP3' AND p.raw_quote_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN 'HIP3_COLLATERAL_INFERRED_FROM_FEE_TOKEN'
            WHEN p.market_type = 'OUTCOME_MARKET' THEN 'UNVERIFIED_OUTCOME_MARKET_QUOTE'
            ELSE 'UNVERIFIED_QUOTE_TOKEN'
        END AS notional_valuation_status,
        p.start_position,
        p.closed_pnl_usdc,
        p.is_taker,
        p.liquidity_role,
        -- 原始与标准化手续费字段（明确区分：稳定币直接计价 vs UTC 日终收盘价近似估值 vs 未估值 NULL）
        p.fee_native,
        p.fee_token,
        p.is_maker_rebate,
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN p.fee_native
            WHEN px.close_px IS NOT NULL THEN p.fee_native * px.close_px
            ELSE NULL
        END AS fee_usd,
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN 1.0
            ELSE px.close_px
        END AS fee_valuation_px_usd,
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN 'DIRECT_STABLECOIN'
            WHEN px.close_px IS NOT NULL THEN 'EOD_DAILY_CLOSE_APPROX'
            ELSE 'UNPRICED_MISSING_HISTORICAL_PX'
        END AS fee_valuation_status,
        -- Builder Fee 单独列示（实测验证 Hyperliquid fee 字段已包含 builderFee，严禁相加重复计算）
        p.builder_fee_native,
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') OR p.builder_fee_native = 0.0 THEN p.builder_fee_native
            ELSE p.builder_fee_native
        END AS builder_fee_usd,
        p.has_builder_fee,
        -- 协议净手续费（扣除 builderFee 后的交易所协议净手续费；未估值记录保持 NULL）
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN p.fee_native - p.builder_fee_native
            WHEN px.close_px IS NOT NULL THEN (p.fee_native * px.close_px) - p.builder_fee_native
            ELSE NULL
        END AS protocol_net_fee_usd,
        -- 拆分正手续费与 Maker 返佣（负手续费）
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') AND p.fee_native > 0 THEN p.fee_native
            WHEN px.close_px IS NOT NULL AND p.fee_native > 0 THEN p.fee_native * px.close_px
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') OR px.close_px IS NOT NULL THEN 0.0
            ELSE NULL
        END AS gross_fee_paid_usd,
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') AND p.fee_native < 0 THEN ABS(p.fee_native)
            WHEN px.close_px IS NOT NULL AND p.fee_native < 0 THEN ABS(p.fee_native * px.close_px)
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') OR px.close_px IS NOT NULL THEN 0.0
            ELSE NULL
        END AS maker_rebate_usd,
        -- 净已实现盈亏（Hyperliquid closedPnl 为不含手续费的平仓盈亏，减去已估值总手续费得净值）
        CASE
            WHEN p.fee_token IN ('USDC', 'USDT', 'USDT0', 'USDH') THEN p.closed_pnl_usdc - p.fee_native
            WHEN px.close_px IS NOT NULL THEN p.closed_pnl_usdc - (p.fee_native * px.close_px)
            ELSE NULL
        END AS net_closed_pnl_usd,
        p.twap_id
    FROM priced p
    LEFT JOIN prices px
      ON p.valuation_coin_key = px.price_coin
     AND p.trade_date_utc = px.date_utc
)
SELECT
    *,
    -- 严格分子分母对齐标记：仅当 fee_usd 与 notional_usd 同时完成可靠美元估值时才参与有效费率计算
    (fee_usd IS NOT NULL AND notional_usd IS NOT NULL AND notional_usd > 0) AS is_fee_rate_eligible
FROM valued
