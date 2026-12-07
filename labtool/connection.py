"""ポート選択と接続待ち。

SerialManager.connect() は別スレッドで接続・WHOAMI照合を行い、結果を
event_queue に積む。ここではそのイベントを有限時間だけ待ち、
失敗理由を終了コードへ対応付ける。
"""
from __future__ import annotations

import time
from typing import Callable

from monitor.serial_common import PortInfo

from .exitcodes import CliError, ExitCode

# serial_common 側の接続ウォッチドッグ(5秒)より少し長い外側の安全弁
CONNECT_TIMEOUT_S = 8.0


def choose_port(
    ports: list[PortInfo],
    requested: str | None = None,
    input_fn: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> PortInfo:
    if not ports:
        raise CliError(ExitCode.PORT,
                       "No serial ports detected. Check the USB cable (data cable) and permissions.")

    if requested:
        key = requested.casefold()
        for p in ports:
            if p.device.casefold() == key or p.label.casefold() == key:
                return p
        raise CliError(ExitCode.PORT, f"Port not found: {requested}. Run 'exp ports' to list ports.")

    recommended = [p for p in ports if p.recommended]
    if len(recommended) == 1:
        out(f"Auto-selected: {recommended[0].label}")
        return recommended[0]

    out("Select a serial port:")
    for i, p in enumerate(ports, start=1):
        out(f"  {i}) {p.label}")
    for _ in range(3):
        try:
            answer = input_fn("Number: ").strip()
        except EOFError:
            break
        if answer.isdigit() and 1 <= int(answer) <= len(ports):
            return ports[int(answer) - 1]
        out("Invalid selection.")
    raise CliError(ExitCode.PORT, "No port selected. Use --port to specify one.")


def classify_failure(reason: str) -> ExitCode:
    text = reason.lower()
    if "whoami" in text or "wrong firmware" in text or "timed out" in text:
        return ExitCode.WHOAMI
    return ExitCode.PORT


def connect(
    manager,
    port: PortInfo,
    expected_id: str | None,
    timeout_s: float = CONNECT_TIMEOUT_S,
    poll_s: float = 0.02,
) -> None:
    """接続して WHOAMI 照合まで完了するのを待つ。失敗時は CliError。"""
    started = manager.connect(port.device, expected_id=expected_id)
    deadline = time.monotonic() + timeout_s

    while time.monotonic() < deadline:
        event = manager.get_event()
        if event is None:
            if not started:
                # connect() が即座に False を返し、イベントも無い場合
                raise CliError(ExitCode.PORT, f"Could not start connection to {port.device}.")
            time.sleep(poll_s)
            continue
        kind, detail = event
        if kind == "connected":
            return
        if kind in ("connect_failed", "disconnected"):
            raise CliError(classify_failure(str(detail)), str(detail))

    manager.disconnect()
    raise CliError(ExitCode.WHOAMI, f"Timed out after {timeout_s:.0f} seconds while connecting to {port.device}.")
