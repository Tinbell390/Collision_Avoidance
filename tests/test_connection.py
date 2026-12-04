import time
from types import SimpleNamespace

import pytest

import monitor.serial_common as sc
from labtool.connection import choose_port, classify_failure, connect
from labtool.exitcodes import CliError, ExitCode

from helpers import FakeManager, FakeSerial, make_port


# ---- ポート選択 ------------------------------------------------------
def test_choose_requested_port_by_device():
    ports = [make_port("COM3"), make_port("COM4")]
    assert choose_port(ports, requested="com4", out=lambda s: None).device == "COM4"


def test_choose_requested_port_not_found():
    with pytest.raises(CliError) as e:
        choose_port([make_port("COM3")], requested="COM9", out=lambda s: None)
    assert e.value.code == ExitCode.PORT


def test_choose_auto_single_recommended():
    ports = [make_port("COM3"), make_port("COM9", recommended=False)]
    assert choose_port(ports, out=lambda s: None).device == "COM3"


def test_choose_prompts_when_multiple_recommended():
    ports = [make_port("COM3"), make_port("COM4")]
    answers = iter(["x", "2"])
    chosen = choose_port(ports, input_fn=lambda _: next(answers), out=lambda s: None)
    assert chosen.device == "COM4"


def test_choose_prompts_when_no_recommended_and_gives_up():
    ports = [make_port("COM9", recommended=False)]
    with pytest.raises(CliError) as e:
        choose_port(ports, input_fn=lambda _: "", out=lambda s: None)
    assert e.value.code == ExitCode.PORT


def test_choose_no_ports():
    with pytest.raises(CliError) as e:
        choose_port([])
    assert e.value.code == ExitCode.PORT


# ---- 失敗理由 → 終了コード ---------------------------------------------
@pytest.mark.parametrize("reason,code", [
    ("No WHOAMI response. Check port, firmware, and USB data cable.", ExitCode.WHOAMI),
    ("Wrong firmware: detected 'espnow'. Flash firmware for 'monitor'.", ExitCode.WHOAMI),
    ("Timed out after 5 seconds while opening/identifying COM3.", ExitCode.WHOAMI),
    ("Port not available", ExitCode.PORT),
    ("could not open port 'COM3': PermissionError", ExitCode.PORT),
])
def test_classify_failure(reason, code):
    assert classify_failure(reason) == code


# ---- connect()（偽マネージャ） -------------------------------------------
def test_connect_success():
    m = FakeManager(events=[("connected", "COM3")])
    connect(m, make_port("COM3"), "monitor", timeout_s=1)
    assert m.connect_args == ("COM3", "monitor")


def test_connect_failed_event_maps_to_exit_code():
    m = FakeManager(events=[("connect_failed", "No WHOAMI response. Check port")])
    with pytest.raises(CliError) as e:
        connect(m, make_port(), None, timeout_s=1)
    assert e.value.code == ExitCode.WHOAMI


def test_connect_returns_even_if_no_event_arrives():
    m = FakeManager()
    t0 = time.monotonic()
    with pytest.raises(CliError) as e:
        connect(m, make_port(), None, timeout_s=0.2, poll_s=0.01)
    assert e.value.code == ExitCode.WHOAMI
    assert time.monotonic() - t0 < 1.0
    assert m.disconnected == 1


def test_connect_not_started_and_no_event():
    m = FakeManager(connect_returns=False)
    with pytest.raises(CliError) as e:
        connect(m, make_port(), None, timeout_s=1)
    assert e.value.code == ExitCode.PORT


# ---- 実際の SerialManager + 偽 Serial（無応答ファームでも制御が戻る） -------------
@pytest.fixture
def fast_serial(monkeypatch):
    """起動待ち(1.5秒)だけ省略する。WHOAMI待ちの実時間はそのまま使う。"""
    monkeypatch.setattr(sc, "time", SimpleNamespace(sleep=lambda s: None, monotonic=time.monotonic))
    port = make_port("FAKE0")
    monkeypatch.setattr(sc.SerialManager, "port_details", staticmethod(lambda: [port]))
    return port


def _install_serial(monkeypatch, responses):
    holder = {}

    def factory(**kwargs):
        holder["ser"] = FakeSerial(responses=responses)
        return holder["ser"]

    monkeypatch.setattr(sc.serial, "Serial", factory)
    return holder


def test_real_manager_correct_firmware_connects(monkeypatch, fast_serial):
    _install_serial(monkeypatch, [b"WHOAMI monitor\n"])
    m = sc.SerialManager()
    m.log = lambda text: None
    connect(m, fast_serial, "monitor", timeout_s=5)
    assert m.connected
    m.disconnect()
    assert not m.connected


def test_real_manager_wrong_firmware(monkeypatch, fast_serial):
    _install_serial(monkeypatch, [b"WHOAMI espnow\n"])
    m = sc.SerialManager()
    m.log = lambda text: None
    with pytest.raises(CliError) as e:
        connect(m, fast_serial, "monitor", timeout_s=5)
    assert e.value.code == ExitCode.WHOAMI
    assert "Wrong firmware" in e.value.message
    assert not m.connected


def test_real_manager_silent_firmware_returns_control(monkeypatch, fast_serial):
    _install_serial(monkeypatch, [])   # WHOAMI に一切応答しない
    m = sc.SerialManager()
    m.log = lambda text: None
    t0 = time.monotonic()
    with pytest.raises(CliError) as e:
        connect(m, fast_serial, "monitor", timeout_s=8)
    assert e.value.code == ExitCode.WHOAMI
    assert time.monotonic() - t0 < 8
    assert not m.connected
