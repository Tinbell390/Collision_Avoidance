"""exp コマンドのエントリポイント。

    uv run exp ports
    uv run exp console [--port PORT] [--expect {any,test,espnow,monitor}]
    uv run exp shell test   [--port PORT]     # 実験0: HELLO・MAC確認
    uv run exp shell espnow [--port PORT]     # 実験1: HELLO / addpeer / ping / datareq
    uv run exp shell tune   [--port PORT]     # 実験2: speed / gain / start / finish
    uv run exp shell collide [--port PORT]    # 実験3: start [--collision] / finish
    uv run exp analyze {2,3} FILE...          # 保存済みログの解析

終了コードは labtool.exitcodes.ExitCode を参照。
"""
from __future__ import annotations

import argparse
import sys

from monitor.serial_common import SerialManager

from . import __version__
from pathlib import Path

from .analysis_runner import make_async_analyzer, run_script
from .connection import choose_port, connect
from .exitcodes import CliError, ExitCode
from .ports import run_ports
from .logging_manager import LoggingSerialManager
from .paths import EXP2_ANALYSIS, EXP3_ANALYSIS, LOG_DIR
from .repl import CliSerialManager, Repl, StdinReader
from .shells import SHELLS

ANALYSIS_SCRIPTS = {"exp2": EXP2_ANALYSIS, "exp3": EXP3_ANALYSIS}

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
             "espnow": "実験1: ESP-NOW通信確認（env:espnow）",
             "tune": "実験2: 単独走行・PIDゲイン調整（env:monitor）",
             "collide": "実験3: 衝突・衝突回避（env:monitor）"}
    for name in SHELLS:
        sp = shell_sub.add_parser(name, help=helps.get(name, name))
        sp.add_argument("--port", help="接続するポート。省略時は自動選択")

    analyze = sub.add_parser("analyze", help="保存済みログ(CSV)を解析して output/ にレポートを出力する")
    analyze.add_argument("experiment", choices=("2", "3"), help="2: 単独走行 / 3: 衝突回避（2台分）")
    analyze.add_argument("files", nargs="+", metavar="FILE",
                         help="CSVファイル。ファイル名のみの場合は log/ から探す")
    return parser


def _logging_manager_factory(spec):
    def factory():
        manager = LoggingSerialManager(spec.log_mode, analyze=lambda files: None)
        manager.receiver.analyze = make_async_analyzer(ANALYSIS_SCRIPTS[spec.analysis], manager.log)
        return manager
    return factory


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
    if spec.log_mode and kwargs.get("manager_factory") is None:
        kwargs["manager_factory"] = _logging_manager_factory(spec)
    return _session(args, spec.expect, commands=spec.commands,
                    help_lines=spec.help_lines, passthrough=False, **kwargs)


def run_console(args, **kwargs) -> int:
    expected = None if args.expect == "any" else args.expect
    return _session(args, expected, **kwargs)


def _resolve_csv(name: str) -> str:
    path = Path(name)
    if path.is_file():
        return str(path.resolve())
    candidate = LOG_DIR / name
    if path.parent == Path(".") and candidate.is_file():
        return str(candidate)
    raise CliError(ExitCode.USAGE, f"CSV not found: {name}")


def run_analyze(args, out=print) -> int:
    files = [_resolve_csv(f) for f in args.files]
    if args.experiment == "2":
        results = [run_script(EXP2_ANALYSIS, [f], out) for f in files]
    else:
        if len(files) > 2:
            raise CliError(ExitCode.USAGE, "Experiment 3 takes one or two CSV files (vehicle0 / vehicle1).")
        results = [run_script(EXP3_ANALYSIS, files, out)]
    return int(ExitCode.OK if all(results) else ExitCode.ERROR)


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
        if args.command == "analyze":
            return run_analyze(args)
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