import pytest

import labtool.cli as cli
from labtool.exitcodes import ExitCode


def test_analyze_exp2_runs_script_per_file(tmp_path, monkeypatch):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("x"); b.write_text("x")
    calls = []
    monkeypatch.setattr(cli, "run_script", lambda script, files, log, **k: calls.append((script.name, files)) or True)
    assert cli.main(["analyze", "2", str(a), str(b)]) == ExitCode.OK
    assert calls == [("exp2_analysis.py", [str(a.resolve())]), ("exp2_analysis.py", [str(b.resolve())])]


def test_analyze_exp3_passes_both_files_at_once(tmp_path, monkeypatch):
    a, b = tmp_path / "x_vehicle0.csv", tmp_path / "x_vehicle1.csv"
    a.write_text("x"); b.write_text("x")
    calls = []
    monkeypatch.setattr(cli, "run_script", lambda script, files, log, **k: calls.append((script.name, files)) or True)
    assert cli.main(["analyze", "3", str(a), str(b)]) == ExitCode.OK
    assert calls == [("exp3_analysis.py", [str(a.resolve()), str(b.resolve())])]


def test_analyze_failure_returns_error_code(tmp_path, monkeypatch):
    a = tmp_path / "a.csv"; a.write_text("x")
    monkeypatch.setattr(cli, "run_script", lambda *a, **k: False)
    assert cli.main(["analyze", "2", str(a)]) == ExitCode.ERROR


def test_analyze_missing_file_is_usage_error(capsys):
    assert cli.main(["analyze", "3", "does_not_exist.csv"]) == ExitCode.USAGE
    assert "CSV not found" in capsys.readouterr().err


def test_analyze_exp3_rejects_three_files(tmp_path, monkeypatch):
    files = []
    for i in range(3):
        f = tmp_path / f"f{i}.csv"; f.write_text("x"); files.append(str(f))
    assert cli.main(["analyze", "3", *files]) == ExitCode.USAGE


def test_analyze_bad_experiment_is_usage_error():
    with pytest.raises(SystemExit) as e:
        cli.main(["analyze", "9", "a.csv"])
    assert e.value.code == ExitCode.USAGE