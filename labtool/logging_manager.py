"""ログ転送を解釈する SerialManager（exp2 / exp3 用）。"""
from __future__ import annotations

from monitor.log_receiver import LogReceiver

from .paths import LOG_DIR
from .repl import CliSerialManager


class LoggingSerialManager(CliSerialManager):
    def __init__(self, mode: str, analyze, log_dir=None):
        super().__init__()
        self.receiver = LogReceiver(
            send=self.send,
            log=self.log,
            log_dir=str(log_dir or LOG_DIR),
            analyze=analyze,
            mode=mode,
        )

    def handle_line(self, text: str) -> None:
        self.receiver.feed(text)

    @property
    def data_failed(self) -> bool:      # type: ignore[override]
        return self.receiver.failed