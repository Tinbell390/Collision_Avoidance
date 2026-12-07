import queue

from labtool.exitcodes import ExitCode
from labtool.repl import CliSerialManager, Repl

from helpers import FakeManager, ListReader


def run_repl(manager, lines, **kwargs):
    out: list[str] = []
    written: list[str] = []
    repl = Repl(manager, ListReader(lines), out=out.append, write=written.append,
                poll_s=0.0, **kwargs)
    code = repl.run()
    return code, out, written


def test_passthrough_sends_raw_line_and_quit():
    m = FakeManager()
    code, out, _ = run_repl(m, ["speed 100", "quit"])
    assert code == ExitCode.OK
    assert m.sent == ["speed 100"]
    assert "> speed 100" in out          # 受信キュー経由でエコーされる
    assert m.disconnected == 1


def test_eof_leaves_cleanly():
    m = FakeManager()
    code, _, _ = run_repl(m, [])
    assert code == ExitCode.OK
    assert m.disconnected == 1


def test_blank_line_is_ignored():
    m = FakeManager()
    run_repl(m, ["", "   ", "quit"])
    assert m.sent == []


def test_help_does_not_send():
    m = FakeManager()
    _, out, _ = run_repl(m, ["help", "quit"])
    assert m.sent == []
    assert any("quit" in line for line in out)


def test_registered_command_takes_precedence():
    m = FakeManager()
    calls = []
    commands = {"hello": lambda args, repl: calls.append(args)}
    run_repl(m, ["hello a b", "quit"], commands=commands)
    assert calls == [["a", "b"]]
    assert m.sent == []


def test_unknown_command_when_passthrough_disabled():
    m = FakeManager()
    _, out, _ = run_repl(m, ["bogus", "quit"], passthrough=False)
    assert m.sent == []
    assert any("Unknown command" in line for line in out)


def test_connection_lost_returns_port_error():
    m = FakeManager(events=[("disconnected", "device disconnected")])
    code, out, _ = run_repl(m, ["speed 1"])
    assert code == ExitCode.PORT
    assert any("Connection lost" in line for line in out)
    assert m.disconnected == 1


def test_user_disconnect_event_is_not_an_error():
    m = FakeManager(events=[("disconnected", "User disconnected")])
    code, _, _ = run_repl(m, ["quit"])
    assert code == ExitCode.OK


def test_incoming_messages_are_displayed_by_repl():
    m = FakeManager()
    m.message_queue.put("HELLO FROM ESP32-C3")
    _, out, written = run_repl(m, ["quit"])
    assert "HELLO FROM ESP32-C3" in out
    assert "> " in written                # プロンプトが表示される


def test_prompt_is_erased_before_late_messages():
    m = FakeManager()
    out, written = [], []
    repl = Repl(m, ListReader([]), out=out.append, write=written.append, poll_s=0.0)
    repl._show_prompt()
    m.message_queue.put("late line")
    repl._drain_messages()
    assert out == ["late line"]
    assert written[0] == "> " and written[1].startswith("\r")


def test_cli_manager_log_does_not_print_and_drops_oldest(capsys):
    m = CliSerialManager()
    for i in range(5001):
        m.log(f"line {i}")
    assert capsys.readouterr().out == ""
    assert m.message_queue.qsize() == 5000
    assert m.get_message() == "line 1"    # 最古の1件が捨てられている
