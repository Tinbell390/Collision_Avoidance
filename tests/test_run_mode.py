import pytest

from labtool.exitcodes import ExitCode
from labtool.repl import Repl
from labtool.shells import COLLIDE_SHELL, TUNE_SHELL

from helpers import FakeManager


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class ScriptReader:
    """各要素: 入力行 / ("wait", 秒) で時計を進める。尽きたらEOF。"""

    def __init__(self, items, clock, end_without_eof=None):
        from labtool.repl import EOF_MARK
        self.items = list(items) + ([] if end_without_eof else [EOF_MARK])
        self.clock = clock
        self.end_without_eof = end_without_eof   # 指定時は、尽きたら切断イベントで終了する（EOFのfinishを避ける）

    def get(self, timeout):
        while self.items:
            item = self.items.pop(0)
            if isinstance(item, tuple) and item[0] == "wait":
                self.clock.t += item[1]
                continue
            return item
        if self.end_without_eof is not None:
            self.end_without_eof.event_queue.put(("disconnected", "test end"))
        return None


def run(spec, items, end_without_eof=False):
    clock = Clock()
    m = FakeManager()
    out, written = [], []
    reader = ScriptReader(items, clock, end_without_eof=m if end_without_eof else None)
    repl = Repl(m, reader, out=out.append, write=written.append,
                poll_s=0.0, commands=spec.commands, passthrough=False,
                help_lines=spec.help_lines, clock=clock)
    code = repl.run()
    return code, m, out, written


def test_any_input_starts_and_next_input_after_debounce_finishes():
    code, m, out, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "x", ("wait", 0.6), "y"])
    assert code == ExitCode.OK
    assert m.sent == ["start lonery", "finish"]
    assert any("STARTED" in o for o in out)


def test_empty_enter_counts_as_input():
    _, m, _, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "", ("wait", 1.0), ""])
    assert m.sent == ["start lonery", "finish"]


def test_inputs_within_debounce_are_ignored():
    _, m, out, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "", ("wait", 0.1), "", "", ("wait", 0.2), "x"],
                       end_without_eof=True)
    # START後 0.1, 0.1, 0.3 秒の入力はすべて無視され、finish は送られない
    assert m.sent == ["start lonery"]
    assert sum("ignored" in o for o in out) == 3


def test_debounce_boundary_is_measured_from_start_input():
    _, m, _, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "", ("wait", 0.49), "x"], end_without_eof=True)
    assert m.sent == ["start lonery"]                      # 0.49s: まだ無視
    _, m, _, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "", ("wait", 0.5), "x"])
    assert m.sent == ["start lonery", "finish"]            # 0.5s: 受け付ける


def test_returns_to_normal_mode_after_finish():
    _, m, _, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "", ("wait", 1), "", "speed 100"])
    assert m.sent == ["start lonery", "finish", "speed 100"]


def test_cancel_before_start_sends_nothing():
    _, m, out, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "cancel", "speed 90"])
    assert m.sent == ["speed 90"]
    assert any("Cancelled" in o for o in out)


def test_cancel_while_running_is_just_another_input():
    _, m, _, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), "", ("wait", 1), "cancel"])
    assert m.sent == ["start lonery", "finish"]


def test_eof_while_running_sends_finish():
    _, m, _, _ = run(TUNE_SHELL, ["run", ("wait", 0.6), ""])
    assert m.sent == ["start lonery", "finish"]


def test_eof_while_armed_sends_nothing():
    _, m, _, _ = run(TUNE_SHELL, ["run"])
    assert m.sent == []


def test_prompt_shows_state():
    _, _, _, written = run(TUNE_SHELL, ["run", ("wait", 0.6), "", ("wait", 1), ""])
    joined = "".join(written)
    assert "[ARMED] > " in joined and "[RUNNING] > " in joined


def test_help_and_usage():
    _, m, out, _ = run(TUNE_SHELL, ["run now", ("wait", 0.6), "help"])
    assert m.sent == []
    assert any("Usage: run" in o for o in out)
    assert any("RUN MODE" in o for o in out)


# ---- collide ---------------------------------------------------------
@pytest.mark.parametrize("line,start", [
    ("run", "start"),
    ("run --collision", "start collision"),
    ("run collision", "start collision"),
])
def test_collide_run_variants(line, start):
    _, m, _, _ = run(COLLIDE_SHELL, [line, ("wait", 0.6), "", ("wait", 1), ""])
    assert m.sent == [start, "finish"]


def test_collide_run_rejects_unknown_flag():
    _, m, out, _ = run(COLLIDE_SHELL, ["run --bogus", ("wait", 0.6), "speed"])
    assert m.sent == []
    assert any("Usage: run [--collision]" in o for o in out)


def test_input_right_after_run_is_ignored_and_does_not_start():
    # "run" の Enter が二重に入った場合: 0.5秒以内の入力ではスタートしない
    _, m, out, _ = run(TUNE_SHELL, ["run", "", "", ("wait", 0.6), ""], end_without_eof=True)
    assert m.sent == ["start lonery"]            # 0.6秒後の入力でだけ START
    assert sum("of RUN MODE" in o for o in out) == 2


def test_cancel_works_immediately_after_run():
    _, m, out, _ = run(TUNE_SHELL, ["run", "cancel"])
    assert m.sent == []
    assert any("Cancelled" in o for o in out)