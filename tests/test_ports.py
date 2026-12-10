from monitor.serial_common import SerialManager
from labtool.cli import main
from labtool.exitcodes import ExitCode

from helpers import make_port


def _patch_ports(monkeypatch, ports):
    monkeypatch.setattr(SerialManager, "port_details", staticmethod(lambda: ports))


def test_ports_lists_recommended(monkeypatch, capsys):
    _patch_ports(monkeypatch, [make_port("COM3"), make_port("COM9", recommended=False, vid=None, pid=None, sn=None)])
    assert main(["ports"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "COM3" in out and "303A:1001" in out and "YES" in out
    assert "COM9" in out and "unknown" in out


def test_ports_none_detected_returns_port_error(monkeypatch, capsys):
    _patch_ports(monkeypatch, [])
    assert main(["ports"]) == ExitCode.PORT
    assert "No serial ports detected" in capsys.readouterr().out
