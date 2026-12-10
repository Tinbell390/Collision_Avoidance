import pytest

import labtool.cli as cli
from labtool.exitcodes import ExitCode
from labtool.repl import Repl
from labtool.shells import COLLIDE_SHELL, ESPNOW_SHELL, SHELLS, TEST_SHELL, TUNE_SHELL, _normalize_mac
from monitor.serial_common import SerialManager

from helpers import FakeManager, ListReader, make_port


def run_shell_spec(spec, lines):
    m = FakeManager()
    out = []
    repl = Repl(m, ListReader(lines + ["quit"]), out=out.append, write=lambda s: None,
                poll_s=0.0, commands=spec.commands, passthrough=False,
                help_lines=spec.help_lines)
    code = repl.run()
    return code, m, out


# ---- MAC検証 -----------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("aa:bb:cc:dd:ee:ff", "AA:BB:CC:DD:EE:FF"),
    ("AA:BB:CC:DD:EE:FF", "AA:BB:CC:DD:EE:FF"),
    ("AA-BB-CC-DD-EE-FF", None),
    ("AA:BB:CC:DD:EE", None),
    ("AA:BB:CC:DD:EE:GG", None),
    ("", None),
])
def test_normalize_mac(text, expected):
    assert _normalize_mac(text) == expected


# ---- exp0（test）------------------------------------------------------
def test_test_shell_hello():
    code, m, _ = run_shell_spec(TEST_SHELL, ["hello"])
    assert code == ExitCode.OK
    assert m.sent == ["HELLO"]


def test_test_shell_rejects_unknown_input_instead_of_sending():
    _, m, out = run_shell_spec(TEST_SHELL, ["HELO"])
    assert m.sent == []
    assert any("Unknown command" in line for line in out)


def test_raw_passthrough_command():
    _, m, _ = run_shell_spec(TEST_SHELL, ["raw WHOAMI"])
    assert m.sent == ["WHOAMI"]


def test_raw_without_argument_shows_usage():
    _, m, out = run_shell_spec(TEST_SHELL, ["raw"])
    assert m.sent == []
    assert any("Usage: raw" in line for line in out)


# ---- exp1（espnow）----------------------------------------------------
def test_espnow_commands_match_firmware_format():
    mac = "aa:bb:cc:dd:ee:ff"
    _, m, _ = run_shell_spec(ESPNOW_SHELL, [
        "hello", f"addpeer {mac}", f"ping {mac}", f"datareq {mac}",
    ])
    assert m.sent == [
        "HELLO",
        "addpeer AA:BB:CC:DD:EE:FF",     # ファームは "addpeer " の8文字で MAC を切り出す
        "PING AA:BB:CC:DD:EE:FF",        # "PING " の5文字
        "DATAREQ AA:BB:CC:DD:EE:FF",     # "DATAREQ " の8文字
    ]


@pytest.mark.parametrize("line", ["ping", "ping xyz", "addpeer AA:BB", "datareq 1 2"])
def test_espnow_invalid_mac_is_not_sent(line):
    _, m, out = run_shell_spec(ESPNOW_SHELL, [line])
    assert m.sent == []
    assert any("Usage:" in o for o in out)


def test_help_lists_shortcuts():
    _, _, out = run_shell_spec(ESPNOW_SHELL, ["help"])
    text = "\n".join(out)
    assert "addpeer <MAC>" in text and "datareq <MAC>" in text


# ---- CLI 結線 ----------------------------------------------------------
def test_shell_names_registered():
    assert set(SHELLS) == {"test", "espnow", "tune", "collide"}


@pytest.mark.parametrize("name,expect", [("test", "test"), ("espnow", "espnow")])
def test_cli_shell_expects_matching_firmware(monkeypatch, name, expect):
    monkeypatch.setattr(SerialManager, "port_details", staticmethod(lambda: [make_port("COM3")]))
    manager = FakeManager(events=[("connected", "COM3")])
    args = cli.build_parser().parse_args(["shell", name])
    code = cli.run_shell(
        args,
        manager_factory=lambda: manager,
        reader_factory=lambda: ListReader(["hello", "quit"]),
        out=lambda s: None,
    )
    assert code == ExitCode.OK
    assert manager.connect_args == ("COM3", expect)
    assert manager.sent == ["HELLO"]


def test_cli_shell_requires_name():
    with pytest.raises(SystemExit) as e:
        cli.main(["shell"])
    assert e.value.code == ExitCode.USAGE


def test_cli_shell_unknown_name():
    with pytest.raises(SystemExit) as e:
        cli.main(["shell", "bogus"])
    assert e.value.code == ExitCode.USAGE


def test_cli_shell_wrong_firmware_returns_whoami_code(monkeypatch, capsys):
    monkeypatch.setattr(SerialManager, "port_details", staticmethod(lambda: [make_port("COM3")]))
    manager = FakeManager(events=[("connect_failed", "Wrong firmware: detected 'monitor'. Flash firmware for 'espnow'.")])
    monkeypatch.setattr(cli, "CliSerialManager", lambda: manager)
    monkeypatch.setattr(cli, "StdinReader", lambda: ListReader([]))
    assert cli.main(["shell", "espnow", "--port", "COM3"]) == ExitCode.WHOAMI
    assert "Flash firmware for 'espnow'" in capsys.readouterr().err


# ---- exp2（tune）-------------------------------------------------------
def test_tune_commands_match_firmware_format():
    _, m, out = run_shell_spec(TUNE_SHELL, ["speed 100", "gain 1 0.02 0.5", "start", "finish"])
    assert m.sent == ["speed 100", "gain 1.0 0.02 0.5", "start lonery", "finish"]
    assert any("Waiting for the log transfer" in o for o in out)


@pytest.mark.parametrize("line", ["speed", "speed x", "speed 1 2", "speed 1.5",
                                  "gain", "gain 1 2", "gain a b c", "start now"])
def test_tune_invalid_arguments_are_not_sent(line):
    _, m, out = run_shell_spec(TUNE_SHELL, [line])
    assert m.sent == []
    assert any("Usage:" in o for o in out)


# ---- exp3（collide）----------------------------------------------------
@pytest.mark.parametrize("line,sent", [
    ("start", "start"),
    ("start --collision", "start collision"),
    ("start collision", "start collision"),
    ("start --COLLISION", "start collision"),
])
def test_collide_start(line, sent):
    _, m, _ = run_shell_spec(COLLIDE_SHELL, [line])
    assert m.sent == [sent]


def test_collide_start_rejects_other_flags_and_finish_works():
    _, m, out = run_shell_spec(COLLIDE_SHELL, ["start --bogus", "finish"])
    assert m.sent == ["finish"]
    assert any("Usage: start [--collision]" in o for o in out)


def test_log_shells_declare_modes_and_analysis():
    assert (TUNE_SHELL.log_mode, TUNE_SHELL.analysis) == ("each", "exp2")
    assert (COLLIDE_SHELL.log_mode, COLLIDE_SHELL.analysis) == ("pair", "exp3")
    assert TEST_SHELL.log_mode is None and ESPNOW_SHELL.log_mode is None