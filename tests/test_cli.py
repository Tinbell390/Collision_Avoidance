import pytest

from monitor.serial_common import SerialManager
import labtool.cli as cli
from labtool.exitcodes import CliError, ExitCode

from helpers import FakeManager, ListReader, make_port


def test_no_command_is_usage_error():
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code == ExitCode.USAGE


def test_invalid_expect_is_usage_error():
    with pytest.raises(SystemExit) as e:
        cli.main(["console", "--expect", "bogus"])
    assert e.value.code == ExitCode.USAGE


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0
    assert "exp" in capsys.readouterr().out


def test_console_without_ports_returns_port_error(monkeypatch, capsys):
    monkeypatch.setattr(SerialManager, "port_details", staticmethod(lambda: []))
    assert cli.main(["console"]) == ExitCode.PORT
    assert "No serial ports" in capsys.readouterr().err


def test_console_happy_path_with_fakes(monkeypatch):
    monkeypatch.setattr(SerialManager, "port_details", staticmethod(lambda: [make_port("COM3")]))
    manager = FakeManager(events=[("connected", "COM3")])
    args = cli.build_parser().parse_args(["console", "--expect", "monitor"])
    out = []
    code = cli.run_console(
        args,
        manager_factory=lambda: manager,
        reader_factory=lambda: ListReader(["start", "quit"]),
        out=out.append,
    )
    assert code == ExitCode.OK
    assert manager.connect_args == ("COM3", "monitor")
    assert manager.sent == ["start"]


def test_console_expect_any_does_not_check_firmware(monkeypatch):
    monkeypatch.setattr(SerialManager, "port_details", staticmethod(lambda: [make_port("COM3")]))
    manager = FakeManager(events=[("connected", "COM3")])
    args = cli.build_parser().parse_args(["console"])
    cli.run_console(args, manager_factory=lambda: manager,
                    reader_factory=lambda: ListReader(["quit"]), out=lambda s: None)
    assert manager.connect_args == ("COM3", None)


def test_console_whoami_failure_exit_code(monkeypatch, capsys):
    monkeypatch.setattr(SerialManager, "port_details", staticmethod(lambda: [make_port("COM3")]))
    manager = FakeManager(events=[("connect_failed", "Wrong firmware: detected 'espnow'.")])
    monkeypatch.setattr(cli, "CliSerialManager", lambda: manager)
    monkeypatch.setattr(cli, "StdinReader", lambda: ListReader([]))
    assert cli.main(["console", "--port", "COM3", "--expect", "monitor"]) == ExitCode.WHOAMI
    assert "Wrong firmware" in capsys.readouterr().err
