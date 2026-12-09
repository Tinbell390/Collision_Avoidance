"""exp コマンドのエントリポイント。

    uv run exp ports
    uv run exp console [--port PORT] [--expect {any,test,espnow,monitor}]
    uv run exp shell test   [--port PORT]     # 実験0: HELLO・MAC確認
    uv run exp shell espnow [--port PORT]     # 実験1: HELLO / addpeer / ping / datareq

終了コードは labtool.exitcodes.ExitCode を参照。
"""
from __future__ import annotations

import argparse
import sys

from monitor.serial_common import SerialManager

from . import __version__
from .connection import choose_port, connect
from .exitcodes import CliError, ExitCode
from .ports import run_ports
from .repl import CliSerialManager, Repl, StdinReader
from .shells import SHELLS

# WHOAMI で期待するファームウェア名（env:test / env:espnow / env:monitor）
EXPECT_CHOICES = ("any", "test", "espnow", "monitor")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exp",
        description="車車間通信を用いた衝突回避実験 用CLI",
    )
    parser.add_argument("--version", action="version", version=f"exp {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    sub.add_parser("ports", help="シリアルポートの一覧と推奨判定（ポートは開かない）")

    console = sub.add_parser(
        "console",
        help="ポートに接続して対話する（入力した行をそのままマイコンへ送る）",
    )
    console.add_argument("--port", help="接続するポート（例: COM3, /dev/ttyACM0）。省略時は自動選択")
    console.add_argument(
        "--expect", choices=EXPECT_CHOICES, default="any",
        help="WHOAMIで期待するファーム名。any は照合しない（既定）",
    )

    shell = sub.add_parser("shell", help="実験ごとの対話シェル（ショートカット付き）")
    shell_sub = shell.add_subparsers(dest="shell_name", required=True, metavar="NAME")
    helps = {"test": "実験0: HELLO送信・MACアドレス確認（env:test）",
             "espnow": "実験1: ESP-NOW通信確認（env:espnow）"}
    for name in SHELLS:
        sp = shell_sub.add_parser(name, help=helps.get(name, name))
        sp.add_argument("--port", help="接続するポート。省略時は自動選択")
    return parser


def _session(
    args,
    expected,
    commands=None,
    help_lines=(),
    passthrough=True,
    manager_factory=None,
    reader_factory=None,
    input_fn=input,
    out=print,
) -> int:
    manager_factory = manager_factory or CliSerialManager
    reader_factory = reader_factory or StdinReader
    ports = SerialManager.port_details()
    port = choose_port(ports, requested=args.port, input_fn=input_fn, out=out)

    manager = manager_factory()
    connect(manager, port, expected)

    repl = Repl(manager, reader_factory(), out=out, commands=commands,
                passthrough=passthrough, help_lines=help_lines)
    return repl.run()


def run_shell(args, **kwargs) -> int:
    spec = SHELLS[args.shell_name]
    return _session(args, spec.expect, commands=spec.commands,
                    help_lines=spec.help_lines, passthrough=False, **kwargs)


def run_console(args, **kwargs) -> int:
    expected = None if args.expect == "any" else args.expect
    return _session(args, expected, **kwargs)


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)   # 不正な引数は argparse が終了コード2で終了する
    try:
        if args.command == "ports":
            return run_ports(args)
        if args.command == "console":
            return run_console(args)
        if args.command == "shell":
            return run_shell(args)
    except CliError as err:
        print(f"Error: {err.message}", file=sys.stderr)
        return int(err.code)
    except KeyboardInterrupt:
        print()
        return int(ExitCode.OK)
    parser.error(f"unknown command: {args.command}")
    return int(ExitCode.USAGE)


if __name__ == "__main__":
    sys.exit(main())