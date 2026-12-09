"""tool/ の解析スクリプトをサブプロセスで実行する。

解析が失敗しても、受信済みのCSVは削除しない（保存は解析より先に済んでいる）。
受信スレッドを止めないため、非同期版は別スレッドで実行する。
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, Sequence

DEFAULT_TIMEOUT_S = 120.0


def run_script(
    script,
    files: Sequence[str],
    log: Callable[[str], None],
    timeout_s: float = DEFAULT_TIMEOUT_S,
    python: str | None = None,
) -> bool:
    """解析スクリプトを実行して標準出力を log に流す。成功なら True。"""
    script = Path(script)
    if not script.is_file():
        log(f"Analysis Error : 解析プログラムが見つかりません ({script})")
        return False

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    command = [python or sys.executable, str(script), *[str(f) for f in files]]
    try:
        result = subprocess.run(
            command,
            cwd=str(script.parent),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=env,
        )
    except subprocess.TimeoutExpired:
        log(f"Analysis Error : timed out after {timeout_s:.0f} seconds ({script.name})")
        return False
    except Exception as exc:
        log(f"Analysis Error : {exc}")
        return False

    for line in result.stdout.strip().splitlines():
        log(line)
    if result.returncode != 0:
        log(f"Analysis Error : {script.name} exited with code {result.returncode}")
        for line in result.stderr.strip().splitlines()[-15:]:
            log(line)
        return False
    return True


def make_async_analyzer(
    script,
    log: Callable[[str], None],
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> Callable[[list], None]:
    """LogReceiver に渡す analyze(files) を作る。呼び出しは即座に戻り、別スレッドで解析する。"""

    def analyze(files: list) -> None:
        def worker():
            log("Analyzing log data ...")
            if run_script(script, files, log, timeout_s=timeout_s):
                log("Analysis finished.")

        threading.Thread(target=worker, daemon=True).start()

    return analyze