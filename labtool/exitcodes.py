"""CLI共通の終了コードと例外。"""
from __future__ import annotations

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0              # 正常終了
    ERROR = 1           # 一般的な実行エラー
    USAGE = 2           # 引数・コマンド指定の不正（argparse の既定と同じ）
    PORT = 3            # シリアルポート接続失敗・通信断
    WHOAMI = 4          # WHOAMI照合失敗・タイムアウト
    DATA = 5            # データ受信・保存失敗


class CliError(Exception):
    """終了コード付きのエラー。main() が捕捉してメッセージを表示する。"""

    def __init__(self, code: ExitCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
