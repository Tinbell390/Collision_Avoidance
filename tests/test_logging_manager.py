"""実際の SerialManager 経路（偽デバイス）で FINISH 後のログ転送を通しで確認する。"""
import time
from types import SimpleNamespace

import pytest

import monitor.serial_common as sc
from labtool.connection import connect
from labtool.logging_manager import LoggingSerialManager
from labtool.repl import Repl

from helpers import ListReader, make_port

HEADER = "Time_us,Speed_cm_s,Target_speed_cm_s,PWM,Line_count,EnterTime_us,ExitTime_us"


class Device:
    """monitor ファームの代役。finish を受けると COUNT/BEGIN/END を流し、ACK を待つ。"""

    def __init__(self, **kwargs):
        self.q = [b"WHOAMI monitor\n"]
        self.is_open = False
        self.dtr = self.rts = None
        self.port = None
        self.received = []

    def open(self): self.is_open = True
    def close(self): self.is_open = False
    def reset_input_buffer(self): pass

    def write(self, data):
        text = data.decode().strip()
        self.received.append(text)
        if text == "finish":
            lines = ["Send FINISH", "COUNT 2"]
            for v in (0, 1):
                lines += [f"BEGIN {v}", HEADER, f"1000,100,100,50,1,,", f"2000,110,100,60,2,5,7", f"END {v}"]
            self.q += [(l + "\n").encode() for l in lines]
        elif text == "ACK":
            self.q.append(b"ALL LOGS DELETED\n")
        return len(data)

    def readline(self):
        if self.q:
            return self.q.pop(0)
        time.sleep(0.01)
        return b""


@pytest.fixture
def device(monkeypatch):
    monkeypatch.setattr(sc, "time", SimpleNamespace(sleep=lambda s: None, monotonic=time.monotonic))
    port = make_port("FAKE0")
    monkeypatch.setattr(sc.SerialManager, "port_details", staticmethod(lambda: [port]))
    holder = {}

    def factory(**kwargs):
        holder["dev"] = Device()
        return holder["dev"]

    monkeypatch.setattr(sc.serial, "Serial", factory)
    return port, holder


def test_finish_transfer_saves_acks_and_analyzes(tmp_path, device):
    port, holder = device
    analyzed = []
    manager = LoggingSerialManager("pair", analyze=analyzed.append, log_dir=tmp_path)
    connect(manager, port, "monitor", timeout_s=5)

    out = []
    # finish の後、転送が終わるまで待ってから quit する
    class SlowReader(ListReader):
        def get(self, timeout):
            item = super().get(timeout)
            if item == "quit":
                deadline = time.monotonic() + 5
                while not analyzed and time.monotonic() < deadline:
                    time.sleep(0.02)
            return item

    from labtool.shells import COLLIDE_SHELL
    repl = Repl(manager, SlowReader(["start --collision", "finish", "quit"]), out=out.append,
                write=lambda s: None, poll_s=0.01, commands=COLLIDE_SHELL.commands, passthrough=False)
    code = repl.run()

    assert code == 0
    assert [r for r in holder["dev"].received if r != "WHOAMI"] == ["start collision", "finish", "ACK"]
    files = sorted(p.name for p in tmp_path.glob("*.csv"))
    assert len(files) == 2 and files[0].endswith("_vehicle0.csv") and files[1].endswith("_vehicle1.csv")
    assert len(analyzed) == 1 and len(analyzed[0]) == 2
    assert not any(HEADER in line for line in out)           # CSV本体は画面に出さない
    assert any(line.startswith("Saved :") for line in out)


def test_save_failure_makes_exit_code_5(tmp_path, device, monkeypatch):
    port, _ = device
    import os
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("disk full")))
    manager = LoggingSerialManager("pair", analyze=lambda f: None, log_dir=tmp_path)
    connect(manager, port, "monitor", timeout_s=5)

    class WaitReader(ListReader):
        def get(self, timeout):
            item = super().get(timeout)
            if item == "quit":
                deadline = time.monotonic() + 5
                while not manager.data_failed and time.monotonic() < deadline:
                    time.sleep(0.02)
            return item

    from labtool.shells import COLLIDE_SHELL
    repl = Repl(manager, WaitReader(["finish", "quit"]), out=lambda s: None, write=lambda s: None,
                poll_s=0.01, commands=COLLIDE_SHELL.commands, passthrough=False)
    assert repl.run() == 5