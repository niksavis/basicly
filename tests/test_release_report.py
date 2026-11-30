from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from basicly import merge, release_report, run_record

TAGGED = {"v1.0.0": "2026-11-30T10:00:00+00:00", "v1.1.0": "2026-11-30T12:00:00+00:00"}


def _git(repo: Path, *args: str, when: str = "2026-11-30T09:00:00+00:00") -> None:
    env = {**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when}
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=env)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.name", "T")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    for subject, tag in [
        ("chore: start (acme-0)", "v1.0.0"),
        ("feat: one (acme-1)", None),
        ("fix: two (acme-2)", "v1.1.0"),
    ]:
        when = TAGGED.get(tag or "", "2026-11-30T11:00:00+00:00")
        _git(tmp_path, "commit", "-q", "--allow-empty", "-m", subject, when=when)
        if tag:
            _git(tmp_path, "tag", tag, when=when)
    monkeypatch.setattr(merge, "known_bead_ids", lambda *_: {"acme-0", "acme-1", "acme-2"})
    return tmp_path


def _landing(repo: Path, record: str, at: str, total: float, status: str = "merged") -> None:
    merge._write_landing_timing(
        repo,
        record,
        {"recorded_at": at, "status": status, "total_s": total, "stages": [["merge", total]]},
    )


def _report(repo: Path) -> list[str]:
    return release_report.report(repo, release_report.span_of(repo, "v1.1.0"))


def test_each_record_since_the_previous_tag_is_listed_and_unknown_is_never_zero(
    repo: Path,
) -> None:
    lines = _report(repo)

    assert lines[0] == "release v1.1.0: 2 record(s) since v1.0.0"
    assert lines[1] == "window: unknown (no landing recorded for these records)"
    assert "record acme-0" not in lines
    assert "  landings: unknown" in lines
    assert "  implementation: unknown" in lines
    assert not any(" 0 " in line or line.endswith(" 0") for line in lines)


def test_lane_time_is_shown_beside_the_window_and_never_summed_into_it(repo: Path) -> None:
    _landing(repo, "acme-1", "2026-11-30T11:10:00+00:00", 600.0)
    _landing(repo, "acme-2", "2026-11-30T11:12:00+00:00", 600.0)
    _landing(repo, "acme-2", "2026-11-30T09:30:00+00:00", 60.0)
    _landing(repo, "acme-2", "2026-11-30T11:05:00+00:00", 30.0, status="verify-failed")

    lines = _report(repo)

    assert lines[1].startswith(
        "window: 2026-11-30T11:00:00+00:00 to 2026-11-30T12:00:00+00:00 (1h00m)"
    )
    assert "landing time of all lanes 20m30s" in lines[1]
    assert "not summed into it" in lines[1]
    assert "  landings: 1 merged, 1 not merged" in lines


def test_tokens_split_cached_from_uncached_and_are_never_called_cost(repo: Path) -> None:
    path = repo / run_record.RUN_RECORDS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    dispatch = {
        "input_tokens": 1000,
        "cache_read_tokens": 700,
        "cache_write_tokens": 200,
        "output_tokens": 50,
        "duration_s": 90.0,
        "cost": 4.2,
    }
    path.write_text(json.dumps({"acme-1": [dispatch]}), encoding="utf-8")

    lines = _report(repo)

    assert (
        "  tokens: uncached input 100, cached read 700, cached write 200, output 50 "
        "(token counts, not cost)"
    ) in lines
    assert "  implementation: 1 dispatch(es), 1m30s agent time" in lines
    assert not any("4.2" in line or "$" in line for line in lines)


def test_an_unknown_tag_is_refused_by_name(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo)

    code = release_report.cmd_release(type("Args", (), {"tag": "v9.9.9"})())

    assert code == 1
    assert "no tag 'v9.9.9'" in capsys.readouterr().err
