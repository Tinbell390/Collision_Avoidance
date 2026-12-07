"""exp コマンドのエントリポイント。

    uv run exp ports
    uv run exp console [--port PORT] [--expect {any,test,espnow,monitor}]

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
    return parser


def run_console(
    args,
    manager_factory=None,
    reader_factory=None,
    input_fn=input,
    out=print,
) -> int:
    manager_factory = manager_factory or CliSerialManager
    reader_factory = reader_factory or StdinReader
    ports = SerialManager.port_details()
    port = choose_port(ports, requested=args.port, input_fn=input_fn, out=out)

    expected = None if args.expect == "any" else args.expect
    manager = manager_factory()
    connect(manager, port, expected)

    return Repl(manager, reader_factory(), out=out).run()


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)   # 不正な引数は argparse が終了コード2で終了する
    try:
        if args.command == "ports":
            return run_ports(args)
        if args.command == "console":
            return run_console(args)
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
