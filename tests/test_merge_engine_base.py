from __future__ import annotations

import os
import subprocess
from pathlib import Path

from basicly import merge
from basicly.worktree import Session

CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=repo, env=CLEAN, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def _commit(repo: Path, name: str) -> str:
    (repo / name).write_text(name, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", f"chore: {name}")
    return _git(repo, "rev-parse", "HEAD")


def _lane(tmp_path: Path) -> tuple[Session, Path]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "T")
    _git(repo, "config", "user.email", "t@example.invalid")
    first = _commit(repo, "one.txt")
    lane = tmp_path / "lane"
    _git(repo, "worktree", "add", "-q", "-b", "harness/lane", str(lane), first)
    (lane / "engine").mkdir()
    session = Session("lane", "harness/lane", "main", first, str(lane), "now")
    return session, lane / "engine"


def test_a_lane_engine_older_than_its_base_is_refused_and_named(tmp_path: Path) -> None:
    session, engine = _lane(tmp_path)
    newer = _commit(tmp_path / "repo", "two.txt")

    said = merge.stale_lane_engine(session, engine)

    head = _git(session.path, "rev-parse", "HEAD")
    assert head in said
    assert newer in said
    assert f"git -C {session.path.resolve()} rebase main" in said
    assert "nothing was checked or pushed" in said


def test_a_rebased_lane_engine_passes(tmp_path: Path) -> None:
    session, engine = _lane(tmp_path)
    _commit(tmp_path / "repo", "two.txt")
    _git(session.path, "rebase", "-q", "main")

    assert merge.stale_lane_engine(session, engine) == ""


def test_an_engine_outside_the_lane_is_not_judged(tmp_path: Path) -> None:
    session, _engine = _lane(tmp_path)
    _commit(tmp_path / "repo", "two.txt")

    assert merge.stale_lane_engine(session, tmp_path / "elsewhere") == ""
