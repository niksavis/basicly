from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from basicly import lane_owner, own_cleanup_run, tracker, worktree
from basicly.checkout import git

if TYPE_CHECKING:
    import pytest

SESSION = "session-own"
ENV = {"BASICLY_TRACKER_SESSION": SESSION}
RECORD = "basicly-test"


class Ledger:
    def __init__(self) -> None:
        self.records: list[dict] = []
        self.comments: list[str] = []


def commit(path: Path, name: str) -> str:
    (path / name).write_text(name, encoding="utf-8")
    git(["add", name], cwd=path)
    git(["commit", "-q", "-m", name], cwd=path)
    return git(["rev-parse", "HEAD"], cwd=path).stdout.strip()


def install_ledger(monkeypatch: pytest.MonkeyPatch) -> Ledger:
    found = Ledger()
    monkeypatch.setattr(tracker, "all_records", lambda _root: found.records)
    monkeypatch.setattr(
        tracker, "add_comment", lambda _root, _id, body: found.comments.append(body)
    )
    return found


def make_repo(tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    git(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=tmp_path)
    repo = tmp_path / "repo"
    git(["init", "-q", "-b", "main", str(repo)], cwd=tmp_path)
    for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid")):
        git(["config", key, value], cwd=repo)
    git(["config", "commit.gpgsign", "false"], cwd=repo)
    commit(repo, "readme")
    git(["remote", "add", "origin", str(origin)], cwd=repo)
    git(["push", "-q", "-u", "origin", "main"], cwd=repo)
    git(["remote", "set-head", "origin", "main"], cwd=repo)
    return repo


def make_lane(main: Path, name: str, owner: str | None = SESSION) -> tuple[Path, str]:
    branch = f"harness/{name}"
    path = worktree.worktrees_root(main) / name
    git(["worktree", "add", "-q", "-b", branch, str(path), "main"], cwd=main)
    base = git(["rev-parse", "HEAD"], cwd=main).stdout.strip()
    head = commit(path, f"{name}.txt")
    stamp = "2026-12-02T00:00:00+00:00"
    worktree.save_session(worktree.Session(name, branch, "main", base, str(path), stamp), main)
    environ = {"BASICLY_TRACKER_SESSION": owner} if owner else {}
    lane_owner.record(worktree.session_file(name, main), environ)
    return path, head


def land(main: Path, head: str) -> None:
    git(["merge", "-q", "--no-ff", "-m", "land", head], cwd=main)
    git(["push", "-q", "origin", "main"], cwd=main)


def land_a_copy(main: Path, head: str) -> None:
    git(["cherry-pick", "-x", head], cwd=main)
    git(["push", "-q", "origin", "main"], cwd=main)


def cleanup(main: Path, home: Path, env: Mapping[str, str] = ENV, **flags: Any) -> list[str]:
    lines: list[str] = []
    discard = list(flags.get("discard", ()))
    end, temp = bool(flags.get("end")), home.parent / "temp"
    dry, backups = bool(flags.get("dry_run")), bool(flags.get("backups"))
    options = own_cleanup_run.Options(dry, RECORD, discard, home, end, temp, backups)
    own_cleanup_run.run(main, env, options, lines.append)
    return lines


def verdict(lines: list[str], name: str) -> str:
    return next(line for line in lines if line.startswith(f"worktree {name} "))


def branch_exists(main: Path, name: str) -> bool:
    found = git(
        ["show-ref", "--verify", "--quiet", f"refs/heads/harness/{name}"], cwd=main, check=False
    )
    return found.returncode == 0
