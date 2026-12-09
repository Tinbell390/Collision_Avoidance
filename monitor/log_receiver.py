"""ログ転送（COUNT / BEGIN / END / ACK）の受信状態機械。GUI非依存。

マイコン（monitor ファーム）は FINISH の後に次の形式でログを送ってくる。

    COUNT <n>            転送するログファイル数
    BEGIN <vehicle>      vehicle のCSV開始
    <CSV行> ...          ヘッダ行 + データ行
    END <vehicle>        vehicle のCSV終了
    （n個ぶん繰り返し）
    ← 全部受け取ったら PC から ACK を返す → マイコンが "ALL LOGS DELETED"

exp2_monitor.py / exp3_monitor.py にあった同じ処理をここへ集約したもの。
旧GUIと新CLIの両方から使える（GUIや matplotlib には依存しない）。

mode:
  "each" : 実験2。ファイルを保存するたびに解析を起動する（1台分のログ）
  "pair" : 実験3。全件受信しACKを返した後、vehicle0/1 が揃っていれば解析を起動する
           ファイル名の時間部分は COUNT 受信時に1回だけ発行し、両車で共有する
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Callable


class LogReceiver:
    def __init__(
        self,
        send: Callable[[str], None],
        log: Callable[[str], None],
        log_dir: str,
        analyze: Callable[[list], None],
        mode: str = "each",
        now: Callable[[], datetime] = datetime.now,
    ):
        if mode not in ("each", "pair"):
            raise ValueError(f"unknown mode: {mode}")
        self.send = send
        self.log = log
        self.log_dir = log_dir
        self.analyze = analyze
        self.mode = mode
        self.now = now

        self.receiving = False
        self.current_vehicle: int | None = None
        self.csv_buffer: list[str] = []
        self.expected_count: int | None = None
        self.received_count = 0
        self.session_timestamp: str | None = None
        self.saved_files: dict[int, str] = {}
        self.failed = False        # 保存に失敗したら True（終了コード5の判定に使う）

    # ------------------------------------------------------------------
    def feed(self, text: str) -> None:
        """シリアルから受信した1行（strip済み・空行でない）を処理する。"""
        if text.startswith("COUNT"):
            self._on_count(text)
        elif text.startswith("BEGIN"):
            self._on_begin(text)
        elif text.startswith("END"):
            self._on_end()
        elif text == "ALL LOGS DELETED":
            self.log(text)
        elif self.receiving:
            self.csv_buffer.append(text)
        else:
            self.log(text)

    # ------------------------------------------------------------------
    def _on_count(self, text: str) -> None:
        parts = text.split()
        self.expected_count = None
        if len(parts) == 2 and parts[1].isdigit():
            self.expected_count = int(parts[1])
        self.received_count = 0
        # 新しい転送セッション。両車で同じ時刻名にするため、ここで1回だけ発行する
        self.session_timestamp = self.now().strftime("%Y%m%d_%H%M%S")
        self.saved_files = {}
        self.log(f"Expecting {self.expected_count} log file(s)")

    def _on_begin(self, text: str) -> None:
        parts = text.split()
        vehicle = 0
        if len(parts) == 2 and parts[1].isdigit():
            vehicle = int(parts[1])
        self.current_vehicle = vehicle
        self.receiving = True
        self.csv_buffer = []
        self.log(f"Receiving Vehicle {vehicle}")

    def _on_end(self) -> None:
        if not self.receiving or self.current_vehicle is None:
            self.log("Warning: END received without BEGIN (ignored)")
            return

        vehicle = self.current_vehicle
        path = self._save_csv(vehicle)
        self.receiving = False
        self.current_vehicle = None
        self.received_count += 1

        if path is not None and self.mode == "each":
            self.analyze([path])

        if self.expected_count is not None and self.received_count >= self.expected_count:
            self.send("ACK")
            if self.mode == "pair":
                self._analyze_pair()
            self.expected_count = None
            self.received_count = 0

    # ------------------------------------------------------------------
    def _analyze_pair(self) -> None:
        if 0 not in self.saved_files or 1 not in self.saved_files:
            self.log("Analysis skipped : vehicle0/vehicle1 のログが揃っていません")
            return
        self.analyze([self.saved_files[0], self.saved_files[1]])

    def _save_csv(self, vehicle: int) -> str | None:
        """一時ファイルへ書いてから移動する。既存ファイルは上書きせず連番を付ける。"""
        os.makedirs(self.log_dir, exist_ok=True)
        if self.session_timestamp is None:       # BEGIN/END だけ来た場合の保険
            self.session_timestamp = self.now().strftime("%Y%m%d_%H%M%S")
        stamp = self.session_timestamp

        path = os.path.join(self.log_dir, f"{stamp}_vehicle{vehicle}.csv")
        suffix = 1
        while os.path.exists(path):
            path = os.path.join(self.log_dir, f"{stamp}_vehicle{vehicle}_{suffix}.csv")
            suffix += 1
        temporary = path + ".tmp"

        try:
            with open(temporary, "w", encoding="utf-8", newline="") as f:
                for line in self.csv_buffer:
                    f.write(line + "\n")
            os.replace(temporary, path)
        except Exception as exc:
            try:
                if os.path.exists(temporary):
                    os.remove(temporary)
            except OSError:
                pass
            self.failed = True
            self.log(f"Save Error : {exc}")
            return None

        self.saved_files[vehicle] = path
        self.log(f"Saved : {path}")
        return path