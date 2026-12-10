import os
from datetime import datetime

import pytest

from monitor.log_receiver import LogReceiver

HEADER = "Time_us,Speed_cm_s,Target_speed_cm_s,PWM,Line_count,EnterTime_us,ExitTime_us"
ROW0 = "1000,100,100,50,1,,"
ROW1 = "2000,110,100,60,2,500000,700000"


class Env:
    def __init__(self, tmp_path, mode):
        self.sent, self.logs, self.analyzed = [], [], []
        self.times = iter([datetime(2026, 12, 9, 10, 0, 0), datetime(2026, 12, 9, 10, 0, 5),
                           datetime(2026, 12, 9, 10, 0, 9)])
        self.rx = LogReceiver(
            send=self.sent.append, log=self.logs.append, log_dir=str(tmp_path),
            analyze=lambda files: self.analyzed.append(list(files)), mode=mode,
            now=lambda: next(self.times),
        )

    def feed(self, *lines):
        for line in lines:
            self.rx.feed(line)


def transfer(env, vehicles):
    env.feed(f"COUNT {len(vehicles)}")
    for v in vehicles:
        env.feed(f"BEGIN {v}", HEADER, ROW0, ROW1, f"END {v}")


# ---- exp3（pair）-------------------------------------------------------
def test_pair_saves_both_with_shared_timestamp_acks_once_and_analyzes(tmp_path):
    env = Env(tmp_path, "pair")
    transfer(env, [0, 1])
    f0 = tmp_path / "20261209_100000_vehicle0.csv"
    f1 = tmp_path / "20261209_100000_vehicle1.csv"
    assert f0.read_text(encoding="utf-8") == f"{HEADER}\n{ROW0}\n{ROW1}\n"
    assert f1.exists()
    assert env.sent == ["ACK"]
    assert env.analyzed == [[str(f0), str(f1)]]
    assert not list(tmp_path.glob("*.tmp"))


def test_pair_ack_only_after_all_files(tmp_path):
    env = Env(tmp_path, "pair")
    env.feed("COUNT 2", "BEGIN 0", HEADER, ROW0, "END 0")
    assert env.sent == [] and env.analyzed == []
    env.feed("BEGIN 1", HEADER, ROW0, "END 1")
    assert env.sent == ["ACK"]


def test_pair_skips_analysis_when_only_one_vehicle(tmp_path):
    env = Env(tmp_path, "pair")
    transfer(env, [0])
    assert env.sent == ["ACK"]
    assert env.analyzed == []
    assert any("Analysis skipped" in m for m in env.logs)


def test_csv_lines_are_not_shown_but_other_lines_are(tmp_path):
    env = Env(tmp_path, "pair")
    env.feed("Send FINISH")
    transfer(env, [0, 1])
    env.feed("ALL LOGS DELETED")
    assert "Send FINISH" in env.logs and "ALL LOGS DELETED" in env.logs
    assert ROW0 not in env.logs and HEADER not in env.logs
    assert "Expecting 2 log file(s)" in env.logs
    assert "Receiving Vehicle 1" in env.logs


def test_new_count_starts_new_session_with_new_timestamp(tmp_path):
    env = Env(tmp_path, "pair")
    transfer(env, [0, 1])
    transfer(env, [0, 1])
    assert (tmp_path / "20261209_100005_vehicle0.csv").exists()
    assert len(list(tmp_path.glob("*.csv"))) == 4


def test_existing_file_is_never_overwritten(tmp_path):
    (tmp_path / "20261209_100000_vehicle0.csv").write_text("keep me", encoding="utf-8")
    env = Env(tmp_path, "pair")
    transfer(env, [0, 1])
    assert (tmp_path / "20261209_100000_vehicle0.csv").read_text(encoding="utf-8") == "keep me"
    assert (tmp_path / "20261209_100000_vehicle0_1.csv").exists()


# ---- exp2（each）-------------------------------------------------------
def test_each_analyzes_every_saved_file(tmp_path):
    env = Env(tmp_path, "each")
    transfer(env, [0])
    f0 = tmp_path / "20261209_100000_vehicle0.csv"
    assert env.analyzed == [[str(f0)]]
    assert env.sent == ["ACK"]


# ---- 異常系 -----------------------------------------------------------
def test_save_failure_sets_flag_keeps_no_tmp_and_still_acks(tmp_path, monkeypatch):
    env = Env(tmp_path, "each")

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    transfer(env, [0])
    assert env.rx.failed is True
    assert env.analyzed == []
    assert not list(tmp_path.glob("*.tmp"))
    assert any("Save Error" in m for m in env.logs)


def test_end_without_begin_is_ignored(tmp_path):
    env = Env(tmp_path, "pair")
    env.feed("END 0")
    assert env.sent == [] and not list(tmp_path.glob("*.csv"))
    assert any("without BEGIN" in m for m in env.logs)


def test_malformed_count_does_not_crash_and_never_acks(tmp_path):
    env = Env(tmp_path, "pair")
    env.feed("COUNT x", "BEGIN 0", HEADER, ROW0, "END 0")
    assert env.sent == []


def test_invalid_mode():
    with pytest.raises(ValueError):
        LogReceiver(send=print, log=print, log_dir=".", analyze=print, mode="bogus")