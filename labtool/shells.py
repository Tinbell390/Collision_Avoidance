"""各実験用のショートカットコマンド（REPLに載せる）。

P5: exp0（test）, exp1（espnow）
P6: exp2（tune）, exp3（collide）

マイコン側のコマンド書式（src/serial_test, src/esp-now, src/monitor の loop()）:
    HELLO / addpeer <MAC> / PING <MAC> / DATAREQ <MAC>
    start / start collision / start lonery / finish / speed <int> / gain <kp> <ki> <kd>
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
    log_mode: str | None = None      # ログ転送を解釈する場合 "each"（exp2）/ "pair"（exp3）
    analysis: str | None = None      # 解析スクリプトの識別子 "exp2" / "exp3"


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

# ---- exp2: 単独走行・PIDゲイン調整（env:monitor）---------------------------
def _cmd_finish(args, repl):
    repl.manager.send("finish")
    repl.show("FINISH sent. Waiting for the log transfer ...")


def _cmd_tune_start(args, repl):
    if args:
        repl.show("Usage: start")
        return
    repl.manager.send("start lonery")      # 単独走行（相手の情報を使わない）


def _cmd_speed(args, repl):
    try:
        if len(args) != 1:
            raise ValueError
        speed = int(args[0])
    except ValueError:
        repl.show("Usage: speed <cm/s>   (integer, e.g. speed 100)")
        return
    repl.manager.send(f"speed {speed}")


def _cmd_gain(args, repl):
    try:
        if len(args) != 3:
            raise ValueError
        kp, ki, kd = (float(a) for a in args)
    except ValueError:
        repl.show("Usage: gain <KP> <KI> <KD>   (e.g. gain 1.0 0.0 0.0)")
        return
    repl.manager.send(f"gain {kp} {ki} {kd}")


def _cmd_tune_run(args, repl):
    if args:
        repl.show("Usage: run")
        return
    repl.start_run_mode(
        start=lambda: repl.manager.send("start lonery"),
        finish=lambda: _cmd_finish([], repl),
    )


TUNE_SHELL = ShellSpec(
    name="tune",
    expect="monitor",
    commands={
        "start": _cmd_tune_start,
        "run": _cmd_tune_run,
        "finish": _cmd_finish,
        "speed": _cmd_speed,
        "gain": _cmd_gain,
        "raw": _cmd_raw,
    },
    help_lines=(
        "  speed <cm/s>          set the target speed",
        "  gain <KP> <KI> <KD>   set the PID gains",
        "  run                   RUN MODE: next input = START, the input after = FINISH",
        "                        (any input works, even an empty Enter; for emergency stops)",
        "  start                 start a solo run",
        "  finish                stop; the log is received, saved to log/ and analyzed",
        "  raw <text>            send text to the device as-is",
    ),
    log_mode="each",
    analysis="exp2",
)


# ---- exp3: 衝突・衝突回避（env:monitor）------------------------------------
def _cmd_collide_start(args, repl):
    flags = [a.lower() for a in args]
    if flags in ([], ["--collision"], ["collision"]):
        repl.manager.send("start collision" if flags else "start")
        return
    repl.show("Usage: start [--collision]")


def _cmd_collide_run(args, repl):
    flags = [a.lower() for a in args]
    if flags not in ([], ["--collision"], ["collision"]):
        repl.show("Usage: run [--collision]")
        return
    start_command = "start collision" if flags else "start"
    repl.start_run_mode(
        start=lambda: repl.manager.send(start_command),
        finish=lambda: _cmd_finish([], repl),
    )


COLLIDE_SHELL = ShellSpec(
    name="collide",
    expect="monitor",
    commands={
        "start": _cmd_collide_start,
        "run": _cmd_collide_run,
        "finish": _cmd_finish,
        "raw": _cmd_raw,
    },
    help_lines=(
        "  run [--collision]     RUN MODE: next input = START, the input after = FINISH",
        "                        (any input works, even an empty Enter; for emergency stops)",
        "  start --collision     start with the collision flag ON (the cars collide on purpose)",
        "  start                 start with the collision flag OFF (collision avoidance)",
        "  finish                stop; the logs are received, saved to log/ and analyzed",
        "  raw <text>            send text to the device as-is",
    ),
    log_mode="pair",
    analysis="exp3",
)

SHELLS = {spec.name: spec for spec in (TEST_SHELL, ESPNOW_SHELL, TUNE_SHELL, COLLIDE_SHELL)}