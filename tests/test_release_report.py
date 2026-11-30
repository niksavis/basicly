from __future__ import annotations

import argparse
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


def _landing(
    repo: Path, record: str, at: str, total: float, status: str = "merged", **extra: float
) -> None:
    merge._write_landing_timing(
        repo,
        record,
        {
            "recorded_at": at,
            "status": status,
            "total_s": total,
            "stages": [["merge", total]],
            **extra,
        },
    )


def _report(repo: Path) -> list[str]:
    return release_report.report(repo, "v1.1.0")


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

    assert lines[1].startswith("window: 2026-11-30T11:00:00+00:00 to 2026-11-30T12:00:00+00:00;")
    assert "landing time of all lanes 20m30s" in lines[1]
    assert "not summed into it" in lines[1]
    assert "  landings: 1 merged, 1 not merged" in lines


def test_a_pr_landing_shows_verification_and_publication_apart(repo: Path) -> None:
    merge._write_landing_timing(
        repo,
        "acme-1",
        {
            "recorded_at": "2026-11-30T11:10:00+00:00",
            "status": "merged",
            "total_s": 330.0,
            "stages": [["preflight", 0.5], ["verify", 300.0], ["merge", 29.5]],
        },
    )
    _landing(repo, "acme-2", "2026-11-30T11:12:00+00:00", 600.0)

    lines = _report(repo)

    assert (
        "  stages: preflight 0.5s, verify 300.0s, merge 29.5s; verify is the verification "
        "and merge the publication"
    ) in lines
    assert "  stages: merge 600.0s; the merge stage includes the CI wait" in lines


def test_queue_wait_shows_the_recorded_wait_and_unknown_for_older_landings(repo: Path) -> None:
    _landing(repo, "acme-1", "2026-11-30T11:10:00+00:00", 600.0, queue_wait_s=42.5)
    _landing(repo, "acme-2", "2026-11-30T11:12:00+00:00", 600.0)

    lines = _report(repo)

    acme_1, acme_2 = lines.index("record acme-1"), lines.index("record acme-2")
    assert "  queue wait: 42.5s" in lines[acme_1:acme_2]
    assert "  queue wait: unknown" in lines[acme_2:]


def test_repair_names_the_failed_landing_and_the_next_start_without_a_length(
    repo: Path,
) -> None:
    _landing(repo, "acme-2", "2026-11-30T11:05:00+00:00", 30.0, status="verify-failed")
    _landing(repo, "acme-2", "2026-11-30T11:40:00+00:00", 60.0)

    lines = _report(repo)

    assert (
        "  repair: landing verify-failed at 2026-11-30T11:05:00+00:00, "
        "next landing started 2026-11-30T11:39:00+00:00"
    ) in lines
    assert not any("repair" in line and line.rstrip().endswith("s") for line in lines)


def test_a_rerun_names_its_reason_or_says_the_reason_is_unknown(repo: Path) -> None:
    _landing(repo, "acme-1", "2026-11-30T10:30:00+00:00", 30.0, status="verify-failed")
    _landing(repo, "acme-1", "2026-11-30T10:50:00+00:00", 60.0)
    _landing(repo, "acme-2", "2026-11-30T11:05:00+00:00", 30.0, status="verify-failed")
    merge._write_landing_timing(
        repo,
        "acme-2",
        {
            "recorded_at": "2026-11-30T11:20:00+00:00",
            "status": "verify-failed",
            "total_s": 30.0,
            "stages": [["merge", 30.0]],
            "detail": "VERIFY-FAILED — shard 5/12 failed",
        },
    )
    merge._write_landing_timing(
        repo,
        "acme-2",
        {
            "recorded_at": "2026-11-30T11:40:00+00:00",
            "status": "merged",
            "total_s": 60.0,
            "stages": [["merge", 60.0]],
            "check_reasons": {"pytest": "changed: tests/test_x.py"},
        },
    )

    lines = _report(repo)

    acme_1, acme_2 = lines.index("record acme-1"), lines.index("record acme-2")
    assert "  rerun: reason unknown" in lines[acme_1:acme_2]
    tail = lines[acme_2:]
    assert "  rerun: reason unknown" in tail
    assert "  rerun: pytest: changed: tests/test_x.py" in tail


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

    code = release_report.cmd_release(argparse.Namespace(tag="v9.9.9"))

    assert code == 1
    assert "no tag 'v9.9.9'" in capsys.readouterr().err
