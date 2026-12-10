import sys
import time

from labtool.analysis_runner import make_async_analyzer, run_script


def write_script(tmp_path, body):
    path = tmp_path / "fake_analysis.py"
    path.write_text(body, encoding="utf-8")
    return path


def test_run_script_logs_stdout_including_japanese(tmp_path):
    script = write_script(tmp_path, "import sys\nprint('解析完了:', *sys.argv[1:])\n")
    logs = []
    assert run_script(script, ["a.csv", "b.csv"], logs.append, timeout_s=20)
    assert logs == ["解析完了: a.csv b.csv"]


def test_run_script_failure_reports_code_and_stderr(tmp_path):
    script = write_script(tmp_path, "import sys\nsys.stderr.write('boom\\n')\nsys.exit(3)\n")
    logs = []
    assert run_script(script, [], logs.append, timeout_s=20) is False
    assert any("exited with code 3" in m for m in logs)
    assert "boom" in logs


def test_run_script_timeout(tmp_path):
    script = write_script(tmp_path, "import time\ntime.sleep(10)\n")
    logs = []
    t0 = time.monotonic()
    assert run_script(script, [], logs.append, timeout_s=0.5) is False
    assert time.monotonic() - t0 < 5
    assert any("timed out" in m for m in logs)


def test_run_script_missing_script(tmp_path):
    logs = []
    assert run_script(tmp_path / "nope.py", [], logs.append) is False
    assert any("見つかりません" in m for m in logs)


def test_async_analyzer_returns_immediately_and_reports(tmp_path):
    script = write_script(tmp_path, "import time\ntime.sleep(0.5)\nprint('done')\n")
    logs = []
    analyze = make_async_analyzer(script, logs.append, timeout_s=20)
    t0 = time.monotonic()
    analyze(["x.csv"])
    assert time.monotonic() - t0 < 0.3            # 受信スレッドを止めない
    deadline = time.monotonic() + 10
    while "Analysis finished." not in logs and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "done" in logs and "Analysis finished." in logs