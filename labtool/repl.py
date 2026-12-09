"""REPL。

- メインスレッド: 受信メッセージの表示とコマンド処理（表示はここ1か所）
- 入力スレッド : 標準入力の読み取りのみ（行をキューへ入れる）
- 受信スレッド : SerialManager 内部（行をキューへ入れる）

受信スレッドからコマンド処理や表示は行わない。入力中の表示が乱れる場合は、
後から prompt_toolkit に差し替えられるよう LineReader の形で分離している。
"""
from __future__ import annotations

import queue
import sys
import threading
from typing import Callable

import serial

from monitor.serial_common import SerialManager

from .exitcodes import ExitCode

EOF_MARK = object()   # 標準入力が閉じたことを表す


class CliSerialManager(SerialManager):
    """表示を REPL に一元化するため、log() は標準出力へ直接 print しない。

    受信した各行は handle_line() に渡す（既定は表示するだけ）。
    ログ転送を解釈したい場合は handle_line() を差し替える（LoggingSerialManager）。
    """

    data_failed = False      # データの受信・保存に失敗したら True（終了コード5）

    def handle_line(self, text: str) -> None:
        self.log(f"{self.rx_prefix}{text}")

    def receive_loop(self):
        while self.running:
            with self._lock:
                ser = self.ser
            if ser is None:
                break
            try:
                line = ser.readline()
                if not line:
                    continue
                text = line.decode(errors="replace").strip()
                if text:
                    self.handle_line(text)
            except (serial.SerialException, OSError) as exc:
                if self.running:
                    self.log(f"Receive Error: {exc}")
                    with self._lock:
                        self.running = False
                        if self.ser is ser:
                            self.ser = None
                    try:
                        ser.close()
                    except Exception:
                        pass
                    self.event_queue.put(("disconnected", str(exc)))
                break
        self.running = False

    def log(self, text):
        message = str(text)
        try:
            self.message_queue.put_nowait(message)
        except queue.Full:
            try:
                self.message_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.message_queue.put_nowait(message)
            except queue.Full:
                pass


class StdinReader:
    """標準入力を読む入力スレッド。get() は最大 timeout 秒だけ待つ。"""

    def __init__(self, stream=None):
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if line == "":
                self._queue.put(EOF_MARK)
                return
            self._queue.put(line.rstrip("\r\n"))

    def get(self, timeout: float):
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None


class Repl:
    HELP = (
        "Commands:\n"
        "  help          show this help\n"
        "  quit / exit   disconnect and leave\n"
        "  (anything else is sent to the device as-is, unless this shell restricts it)"
    )

    def __init__(
        self,
        manager,
        reader,
        out: Callable[[str], None] = print,
        write: Callable[[str], None] | None = None,
        prompt: str = "> ",
        commands: dict[str, Callable[[list[str], "Repl"], None]] | None = None,
        passthrough: bool = True,
        poll_s: float = 0.05,
        help_lines=(),
    ):
        self.manager = manager
        self.reader = reader
        self.out = out
        self.write = write or (lambda s: (sys.stdout.write(s), sys.stdout.flush()))
        self.prompt = prompt
        self.commands = commands or {}
        self.passthrough = passthrough
        self.poll_s = poll_s
        self.help_lines = tuple(help_lines)
        self._prompt_shown = False

    # ---- 表示 -------------------------------------------------
    def _print(self, message: str):
        """表示は必ずここを通す。プロンプトが出ていれば消してから出力する。"""
        if self._prompt_shown:
            self.write("\r" + " " * len(self.prompt) + "\r")
            self._prompt_shown = False
        self.out(message)

    def show(self, message: str):
        """コマンドハンドラ向けの表示用。"""
        self._print(message)

    def _drain_messages(self) -> bool:
        shown = False
        while True:
            message = self.manager.get_message()
            if message is None:
                return shown
            self._print(message)
            shown = True

    def _show_prompt(self):
        if not self._prompt_shown:
            self.write(self.prompt)
            self._prompt_shown = True

    # ---- 本体 -------------------------------------------------
    def run(self) -> int:
        code = ExitCode.OK
        self._drain_messages()
        self._print("Connected. Type 'help' for commands, 'quit' to leave.")
        self._show_prompt()
        try:
            while True:
                if self._drain_messages():
                    self._show_prompt()

                lost = self._check_events()
                if lost is not None:
                    self._print(f"Connection lost: {lost}")
                    code = ExitCode.PORT
                    break

                line = self.reader.get(self.poll_s)
                if line is None:
                    continue
                self._prompt_shown = False   # 入力のEnterで行が進んだ
                if line is EOF_MARK:
                    break
                if not self._handle(line):
                    break
                self._show_prompt()
        finally:
            self.manager.disconnect()
            self._drain_messages()
        if code == ExitCode.OK and getattr(self.manager, "data_failed", False):
            code = ExitCode.DATA
        return int(code)

    def _check_events(self):
        while True:
            event = self.manager.get_event()
            if event is None:
                return None
            kind, detail = event
            if kind == "disconnected" and detail != "User disconnected":
                return detail

    def _handle(self, line: str) -> bool:
        """False を返すと REPL を終了する。"""
        text = line.strip()
        if not text:
            return True
        parts = text.split()
        name = parts[0].lower()
        if name in ("quit", "exit"):
            return False
        if name == "help":
            self._print(self.HELP)
            if self.help_lines:
                self._print("Shortcuts:")
                for line in self.help_lines:
                    self._print(line)
            elif self.commands:
                self._print("Shortcuts: " + ", ".join(sorted(self.commands)))
            return True
        if name in self.commands:
            self.commands[name](parts[1:], self)
            return True
        if self.passthrough:
            self.manager.send(text)
        else:
            self._print(f"Unknown command: {text}  (type 'help')")
        return True