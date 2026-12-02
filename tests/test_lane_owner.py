from __future__ import annotations

from pathlib import Path

from basicly import lane_owner


def test_record_writes_the_first_session_name_and_owner_reads_it(tmp_path: Path):
    lane = tmp_path / "lane.json"
    env = {"ORCH_SESSION_ID": "orch-one", "CLAUDE_CODE_SESSION_ID": "claude-one"}
    lane_owner.record(lane, env)
    assert lane_owner.owner(lane) == "orch-one"


def test_an_unsafe_or_missing_session_removes_the_old_owner(tmp_path: Path):
    lane = tmp_path / "lane.json"
    lane_owner.record(lane, {"BASICLY_TRACKER_SESSION": "first"})
    lane_owner.record(lane, {"BASICLY_TRACKER_SESSION": "../escape"})
    assert lane_owner.owner(lane) == ""
    assert not (tmp_path / "lane.owner").exists()


def test_forget_removes_the_record_and_its_owner(tmp_path: Path):
    lane = tmp_path / "lane.json"
    lane.write_text("{}", encoding="utf-8")
    lane_owner.record(lane, {"BASICLY_TRACKER_SESSION": "first"})
    lane_owner.forget(lane)
    assert not lane.exists() and not (tmp_path / "lane.owner").exists()
