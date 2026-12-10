"""テスト用の偽物（実機・実ポート不要）。"""
from __future__ import annotations

import queue

from monitor.serial_common import PortInfo


def make_port(device="COM3", recommended=True, vid=0x303A, pid=0x1001, sn="ABC", desc="USB Serial"):
    return PortInfo(device, desc, vid, pid, sn, recommended)


class FakeManager:
    """SerialManager のうち CLI が使う部分だけを再現する。"""

    def __init__(self, events=None, connect_returns=True):
        self.message_queue = queue.Queue()
        self.event_queue = queue.Queue()
        for e in events or []:
            self.event_queue.put(e)
        self.connect_returns = connect_returns
        self.sent: list[str] = []
        self.connect_args = None
        self.disconnected = 0

    def connect(self, port, baudrate=115200, expected_id=None):
        self.connect_args = (port, expected_id)
        return self.connect_returns

    def get_message(self):
        try:
            return self.message_queue.get_nowait()
        except queue.Empty:
            return None

    def get_event(self):
        try:
            return self.event_queue.get_nowait()
        except queue.Empty:
            return None

    def send(self, command):
        self.sent.append(command)
        self.message_queue.put("> " + command)

    def disconnect(self):
        self.disconnected += 1
        self.message_queue.put("Disconnected")


class ListReader:
    """行を順に返し、尽きたら EOF を返す入力の代役。"""

    def __init__(self, lines):
        from labtool.repl import EOF_MARK
        self._items = list(lines) + [EOF_MARK]

    def get(self, timeout):
        return self._items.pop(0) if self._items else None


class FakeSerial:
    """serial.Serial の代役。responses は readline が順に返す行。"""

    def __init__(self, responses=(), **kwargs):
        self.responses = list(responses)
        self.is_open = False
        self.written = []
        self.dtr = self.rts = None
        self.port = None

    def open(self):
        self.is_open = True

    def close(self):
        self.is_open = False

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.written.append(data)
        return len(data)

    def readline(self):
        if self.responses:
            return self.responses.pop(0)
        return b""
