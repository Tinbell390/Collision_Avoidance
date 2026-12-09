"""各実験用のショートカットコマンド（REPLに載せる）。

P5: exp0（env:test）, exp1（env:espnow）
P6 で exp2（tune）, exp3（collide）を追加する。

マイコン側のコマンド書式（src/serial_test, src/esp-now の loop()）:
    HELLO / addpeer <MAC> / PING <MAC> / DATAREQ <MAC>
ファーム側は固定長のプレフィックスで MAC を切り出すため、
コマンドと MAC の間は半角スペース1つで送る。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

MAC_PATTERN = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")

Handler = Callable[[list, "object"], None]


@dataclass(frozen=True)
class ShellSpec:
    name: str
    expect: str                      # WHOAMIで期待するファーム名
    commands: dict = field(default_factory=dict)       # 名前 -> handler(args, repl)
    help_lines: tuple = ()           # help に出す説明


def _normalize_mac(text: str) -> str | None:
    if MAC_PATTERN.match(text):
        return text.upper()
    return None


def _cmd_hello(args, repl):
    repl.manager.send("HELLO")


def _mac_command(firmware_command: str, usage: str) -> Handler:
    def handler(args, repl):
        mac = _normalize_mac(args[0]) if len(args) == 1 else None
        if mac is None:
            repl.show(f"Usage: {usage}   (MAC like AA:BB:CC:DD:EE:FF)")
            return
        repl.manager.send(f"{firmware_command} {mac}")
    return handler


def _cmd_raw(args, repl):
    if not args:
        repl.show("Usage: raw <text>   (send text to the device as-is)")
        return
    repl.manager.send(" ".join(args))


TEST_SHELL = ShellSpec(
    name="test",
    expect="test",
    commands={"hello": _cmd_hello, "raw": _cmd_raw},
    help_lines=(
        "  hello                 send HELLO (the board replies with its MAC address)",
        "  raw <text>            send text to the device as-is",
    ),
)

ESPNOW_SHELL = ShellSpec(
    name="espnow",
    expect="espnow",
    commands={
        "hello": _cmd_hello,
        "addpeer": _mac_command("addpeer", "addpeer <MAC>"),
        "ping": _mac_command("PING", "ping <MAC>"),
        "datareq": _mac_command("DATAREQ", "datareq <MAC>"),
        "raw": _cmd_raw,
    },
    help_lines=(
        "  hello                 broadcast HELLO",
        "  addpeer <MAC>         register the peer",
        "  ping <MAC>            send PING and show the round-trip time",
        "  datareq <MAC>         request dummy data",
        "  raw <text>            send text to the device as-is",
    ),
)

SHELLS = {spec.name: spec for spec in (TEST_SHELL, ESPNOW_SHELL)}