WITH src AS (
    SELECT
        LOWER(TRIM(account_address)) AS account_address,
        CAST(time_ms AS BIGINT) AS time_ms,
        EPOCH_MS(CAST(time_ms AS BIGINT)) AS transfer_ts_utc,
        CAST(EPOCH_MS(CAST(time_ms AS BIGINT)) AS DATE) AS transfer_date_utc,
        COALESCE(tx_hash, '') AS tx_hash,
        TRIM(ledger_type) AS ledger_type,
        CAST(raw_amount AS DOUBLE) AS raw_amount,
        UPPER(TRIM(COALESCE(raw_token, 'UNKNOWN'))) AS raw_token,
        COALESCE(CAST(fee_native AS DOUBLE), 0.0) AS transfer_fee_native,
        LOWER(TRIM(source_address)) AS source_address,
        LOWER(TRIM(destination_address)) AS destination_address,
        delta_json
    FROM {{ source('raw_hyperliquid', 'raw_transfers') }}
),
dedup AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY account_address, time_ms, tx_hash, ledger_type, COALESCE(CAST(raw_amount AS VARCHAR), ''), raw_token
            ORDER BY delta_json
        ) AS _rn
    FROM src
)
SELECT
    MD5(
        account_address || '|' || CAST(time_ms AS VARCHAR) || '|' || tx_hash || '|' ||
        ledger_type || '|' || COALESCE(CAST(raw_amount AS VARCHAR), '') || '|' || raw_token
    ) AS transfer_pk,
    account_address,
    time_ms,
    transfer_ts_utc,
    transfer_date_utc,
    tx_hash,
    ledger_type,
    CASE
        WHEN ledger_type = 'deposit' THEN 'EXTERNAL_DEPOSIT'
        WHEN ledger_type = 'withdraw' THEN 'EXTERNAL_WITHDRAWAL'
        WHEN ledger_type IN ('send', 'spotTransfer', 'subAccountTransfer', 'internalTransfer', 'accountClassTransfer', 'cStakingTransfer', 'vaultDeposit', 'vaultWithdraw', 'vaultCreate', 'vaultDistribution') THEN 'INTERNAL_TRANSFER'
        WHEN ledger_type = 'liquidation' THEN 'LIQUIDATION'
        ELSE 'PROTOCOL_OTHER'
    END AS transfer_category,
    (ledger_type IN ('deposit', 'withdraw')) AS is_external_flow,
    raw_amount,
    raw_token,
    transfer_fee_native,
    source_address,
    destination_address
FROM dedup
WHERE _rn = 1
