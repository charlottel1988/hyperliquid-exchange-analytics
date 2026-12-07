"""
dbt Core 统一执行入口 (`exchange-business-analytics/src/warehouse/run_dbt.py`)

改进（Phase 2 验收修复）：
  - 支持 `--save-results <path>` 将 `dbt_project/target/run_results.json` 独立归档（分别保留
    `build_run_results.json` 与 `test_run_results.json`，防止 `dbt test` 覆盖 `dbt build` 验收证据）。
  - 支持 `--log-file <path>` 记录真实执行日志与退出码至 `reports/logs/`。
  - 在受限沙箱环境（macOS 禁用 POSIX `sem_open`）下优雅降级单进程锁，100% 调用官方 `dbtRunner`。

用法（在 exchange-business-analytics 目录下）：
  .venv/bin/python src/warehouse/run_dbt.py --save-results dbt_project/target/build_run_results.json --log-file reports/logs/dbt_build.log -- build --profiles-dir dbt_project --project-dir dbt_project --threads 1
  .venv/bin/python src/warehouse/run_dbt.py --save-results dbt_project/target/test_run_results.json  --log-file reports/logs/dbt_test.log  -- test  --profiles-dir dbt_project --project-dir dbt_project --threads 1
"""
from __future__ import annotations

import io
import json
import multiprocessing
import multiprocessing.context as mp_ctx
import os
import shutil
import sys
import threading
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone


def _patch_sandbox_semlock() -> None:
    try:
        lock = multiprocessing.get_context().RLock()
        del lock
    except PermissionError:
        mp_ctx.BaseContext.RLock = lambda self: threading.RLock()
        mp_ctx.BaseContext.Lock = lambda self: threading.Lock()


def main() -> int:
    _patch_sandbox_semlock()
    from dbt.cli.main import dbtRunner

    argv = sys.argv[1:]
    save_results = None
    log_file = None
    dbt_args: list[str] = []

    i = 0
    while i < len(argv):
        if argv[i] == "--save-results" and i + 1 < len(argv):
            save_results = argv[i + 1]
            i += 2
        elif argv[i] == "--log-file" and i + 1 < len(argv):
            log_file = argv[i + 1]
            i += 2
        elif argv[i] == "--":
            dbt_args.extend(argv[i + 1 :])
            break
        else:
            dbt_args.append(argv[i])
            i += 1

    if not dbt_args:
        dbt_args = ["build", "--profiles-dir", "dbt_project", "--project-dir", "dbt_project", "--threads", "1"]

    buf = io.StringIO()
    started = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with redirect_stdout(buf), redirect_stderr(buf):
        res = dbtRunner().invoke(dbt_args)
    exit_code = 0 if res.success else 1
    out_text = buf.getvalue()
    sys.stdout.write(out_text)

    if save_results:
        src_json = os.path.join("dbt_project", "target", "run_results.json")
        if os.path.exists(src_json):
            os.makedirs(os.path.dirname(save_results), exist_ok=True)
            shutil.copy2(src_json, save_results)
            # 追加记录退出码与命令行元信息
            with open(save_results, "r", encoding="utf-8") as f:
                payload = json.load(f)
            payload["_audit_meta"] = {
                "command": "dbt " + " ".join(dbt_args),
                "started_at_utc": started,
                "exit_code": exit_code,
            }
            with open(save_results, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)

    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"# Command: dbt {' '.join(dbt_args)}\n")
            f.write(f"# Started: {started}\n")
            f.write(f"# ExitCode: {exit_code}\n\n")
            f.write(out_text)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
