from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from basicly import macos_gate

MATRIX = "        os: [ubuntu-latest, windows-latest, macos-latest]\n"
RELEASE = "f" * 40


def _repo(tmp_path: Path, text: str = MATRIX) -> Path:
    path = tmp_path / macos_gate.WORKFLOW
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return tmp_path


def _query(runs: dict[str, list[dict]], jobs: dict[int, list[dict]]) -> macos_gate.Query:
    def answer(argv: list[str]) -> str | None:
        if argv[:2] == ["run", "list"]:
            return json.dumps(runs[argv[argv.index("--workflow") + 1]])
        return json.dumps({"jobs": jobs[int(argv[2])]})

    return answer


def _run(number: int, event: str, at: str, sha: str = "a" * 40) -> dict:
    return {
        "databaseId": number,
        "event": event,
        "createdAt": at,
        "url": f"run/{number}",
        "headSha": sha,
    }


def _mac(conclusion: str, status: str = "completed") -> list[dict]:
    return [
        {"name": "Consumer hooks on ubuntu-latest", "status": "completed", "conclusion": "success"},
        {"name": "Consumer hooks on macos-latest", "status": status, "conclusion": conclusion},
    ]


def test_a_red_latest_macos_run_is_a_note_that_names_the_run_and_its_commit(tmp_path: Path) -> None:
    query = _query(
        {
            "compatibility.yml": [_run(2, "schedule", "2026-11-19T03:17:00Z")],
            "release.yml": [_run(1, "push", "2026-11-18T10:00:00Z")],
        },
        {2: _mac("failure"), 1: _mac("success")},
    )
    reason = macos_gate.note(_repo(tmp_path), RELEASE, query)
    assert reason is not None
    assert "did not pass" in reason
    assert "failure" in reason
    assert "run/2" in reason
    assert f"on commit {'a' * 12}" in reason


def test_a_green_latest_macos_run_allows_the_release(tmp_path: Path) -> None:
    query = _query(
        {
            "compatibility.yml": [_run(2, "schedule", "2026-11-18T03:17:00Z")],
            "release.yml": [_run(3, "push", "2026-11-19T10:00:00Z", RELEASE)],
        },
        {2: _mac("failure"), 3: _mac("success")},
    )
    assert macos_gate.note(_repo(tmp_path), RELEASE, query) is None


def test_push_runs_without_macos_and_unfinished_jobs_are_passed_over(tmp_path: Path) -> None:
    query = _query(
        {
            "compatibility.yml": [
                _run(5, "push", "2026-11-19T11:00:00Z"),
                _run(4, "workflow_dispatch", "2026-11-19T10:00:00Z"),
                _run(2, "schedule", "2026-11-19T03:17:00Z"),
            ],
            "release.yml": [],
        },
        {4: _mac("", status="in_progress"), 2: _mac("cancelled")},
    )
    reason = macos_gate.note(_repo(tmp_path), RELEASE, query)
    assert reason is not None
    assert "cancelled" in reason
    assert "run/2" in reason


@pytest.mark.parametrize(
    ("runs", "expected"),
    [(None, "could not read"), ({"compatibility.yml": [], "release.yml": []}, "no completed")],
)
def test_an_unreadable_or_empty_history_says_macos_was_not_checked(
    tmp_path: Path, runs: dict | None, expected: str
) -> None:
    def query(argv: list[str]) -> str | None:
        if runs is None:
            return None
        return json.dumps(runs[argv[argv.index("--workflow") + 1]])

    reason = macos_gate.note(_repo(tmp_path), RELEASE, query)
    assert reason is not None
    assert reason.startswith(macos_gate.NOT_CHECKED)
    assert expected in reason


def test_a_repository_without_a_macos_job_is_not_asked(tmp_path: Path) -> None:
    def query(argv: list[str]) -> str | None:
        raise AssertionError(argv)

    assert macos_gate.note(tmp_path, RELEASE, query) is None
    reason = macos_gate.note(_repo(tmp_path, "        os: [ubuntu-latest]\n"), RELEASE, query)
    assert reason == f"{macos_gate.NOT_DECLARED} in .github/workflows/compatibility.yml"


def test_a_green_run_with_no_commit_is_not_a_pass(tmp_path: Path) -> None:
    query = _query(
        {"compatibility.yml": [_run(2, "schedule", "2026-11-19T03:17:00Z", "")], "release.yml": []},
        {2: _mac("success")},
    )

    reason = macos_gate.note(_repo(tmp_path), RELEASE, query)

    assert reason is not None
    assert reason.startswith(
        f"macOS passed on an unknown commit, not on the release commit {RELEASE[:12]}"
    )


def test_a_pinned_macos_runner_counts_as_declared(tmp_path: Path) -> None:
    query = _query({"compatibility.yml": [], "release.yml": []}, {})

    reason = macos_gate.note(_repo(tmp_path, "        os: [macos-15]\n"), RELEASE, query)

    assert reason is not None and reason.startswith(macos_gate.NOT_CHECKED)


def test_one_red_macos_job_among_green_ones_is_a_note(tmp_path: Path) -> None:
    jobs = [
        {
            "name": "Consumer hooks on macos-latest 3.14",
            "status": "completed",
            "conclusion": "success",
        },
        {
            "name": "Consumer hooks on macos-latest 3.15",
            "status": "completed",
            "conclusion": "failure",
        },
    ]
    query = _query(
        {
            "compatibility.yml": [_run(2, "schedule", "2026-11-19T03:17:00Z", RELEASE)],
            "release.yml": [],
        },
        {2: jobs},
    )

    reason = macos_gate.note(_repo(tmp_path), RELEASE, query)

    assert reason is not None and "did not pass" in reason and "failure" in reason


def _git(cwd: Path, *args: str) -> str:
    clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    argv = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=True, env=clean)
    return done.stdout.strip()


def test_a_failed_run_on_an_older_commit_says_it_is_older(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "one")
    tested = _git(repo, "rev-parse", "HEAD")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "two")
    release = _git(repo, "rev-parse", "HEAD")
    query = _query(
        {
            "compatibility.yml": [_run(2, "schedule", "2026-11-19T03:17:00Z", tested)],
            "release.yml": [],
        },
        {2: _mac("failure")},
    )

    def older(sha: str) -> bool:
        clean = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        argv = ["git", "merge-base", "--is-ancestor", sha, release]
        return subprocess.run(argv, cwd=repo, check=False, env=clean).returncode == 0

    reason = macos_gate.note(repo, release, query, older)

    assert reason is not None
    assert f"on commit {tested[:12]}, older than the release commit {release[:12]}" in reason
    assert macos_gate.note(repo, tested, query) is not None
    assert "older" not in str(macos_gate.note(repo, tested, query))
    green = _query(
        {
            "compatibility.yml": [_run(3, "schedule", "2026-11-19T03:17:00Z", tested)],
            "release.yml": [],
        },
        {3: _mac("success")},
    )
    passed = macos_gate.note(repo, release, green, older)
    assert passed is not None
    assert passed.startswith(
        f"macOS passed on the older commit {tested[:12]}, not on the release commit {release[:12]}"
    )
    assert macos_gate.note(repo, tested, green, older) is None
