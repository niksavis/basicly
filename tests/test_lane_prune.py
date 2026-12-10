from __future__ import annotations

import importlib.util
import py_compile
from pathlib import Path
from typing import TYPE_CHECKING

from basicly import lane_prune, worktree
from tests.lane_prune_fixture import git, make_repo, no_records

if TYPE_CHECKING:
    import pytest

ENV: dict[str, str] = {}


def test_a_merged_clean_lane_is_removed_and_origin_keeps_its_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("x1-done")
    repo.land("x1-done")
    repo.pull()

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == ["lane cleanup: removed x1-done (merged, clean, no record found)"]
    assert not path.exists()
    assert repo.branches() == ""
    assert "harness/x1-done" in git(repo.main, "ls-remote", "--heads", "origin")


def test_an_unmerged_lane_is_kept_and_reported(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("x2-open")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == ["lane cleanup: kept x2-open: not merged into origin/main"]
    assert path.exists()


def test_a_lane_with_an_untracked_file_is_kept_and_reported(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("x3-dirty")
    repo.land("x3-dirty")
    repo.pull()
    (path / "notes.txt").write_text("keep me\n", encoding="utf-8")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == [
        "lane cleanup: kept x3-dirty: not clean: git status --porcelain lists 1 path(s)"
    ]
    assert (path / "notes.txt").exists()


def test_a_merged_lane_whose_open_record_names_it_is_kept_for_its_live_session(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("x4-busy")
    repo.land("x4-busy")
    repo.pull()

    lines = lane_prune.prune(
        repo.main, ENV, records=lambda _main: ({}, (("acme-x4", "{}"), ("acme-other", "{}")))
    )

    assert lines == ["lane cleanup: kept x4-busy: its record acme-x4 is open"]
    assert path.exists()


def test_the_prune_makes_no_remote_call_and_no_force(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    repo.lane("x5-done")
    repo.land("x5-done")
    repo.pull()
    own: list[list[str]] = []
    inner: list[list[str]] = []
    calls: list[dict[str, object]] = []
    real_git, real_cleanup = worktree.git, worktree.cleanup

    def spy(into: list[list[str]]) -> object:
        def run(args: list[str], **kwargs: object) -> object:
            into.append(list(args))
            return real_git(args, **kwargs)  # type: ignore[arg-type]

        return run

    def spy_cleanup(name: str, **kwargs: object) -> None:
        calls.append(kwargs)
        real_cleanup(name, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(lane_prune, "git", spy(own))
    monkeypatch.setattr(worktree, "git", spy(inner))

    lane_prune.prune(repo.main, ENV, cleanup=spy_cleanup, records=no_records)

    assert calls == [{"force": False, "repo_root": repo.main, "local_only": True}]
    remote = {"push", "fetch", "ls-remote", "pull"}
    assert not {word for args in own for word in args} & (remote | {"--force", "-D"})
    assert not {word for args in inner for word in args} & (remote | {"-D"})
    assert ["branch", "-d", "harness/x5-done"] in inner


def test_a_merged_lane_without_a_session_file_is_removed(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("x6-bare", saved=False)
    repo.land("x6-bare")
    repo.pull()

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == ["lane cleanup: removed x6-bare (merged, clean, no record found)"]
    assert not path.exists()
    assert repo.branches() == ""


def test_an_unmerged_or_dirty_lane_without_a_session_file_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    open_path = repo.lane("x7-open", saved=False)
    dirty_path = repo.lane("x8-dirty", saved=False)
    repo.land("x8-dirty")
    repo.pull()
    (dirty_path / "notes.txt").write_text("keep me\n", encoding="utf-8")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == [
        "lane cleanup: kept x7-open: not merged into origin/main",
        "lane cleanup: kept x8-dirty: not clean: git status --porcelain lists 1 path(s)",
    ]
    assert open_path.exists()
    assert dirty_path.exists()


def test_a_merged_lane_holding_only_ignored_caches_is_removed(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("x9-caches")
    repo.land("x9-caches")
    repo.pull()
    (repo.main / ".git" / "info" / "exclude").write_text(
        "__pycache__/\nnode_modules/\n", encoding="utf-8"
    )
    source = path / "gone.py"
    source.write_text("value = 1\n", encoding="utf-8")
    py_compile.compile(str(source), doraise=True)
    assert Path(importlib.util.cache_from_source(str(source))).is_file()
    source.unlink()
    (path / "web" / "node_modules" / "pkg").mkdir(parents=True)
    (path / "web" / "node_modules" / "pkg" / "index.js").write_text("x\n", encoding="utf-8")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == ["lane cleanup: removed x9-caches (merged, clean, no record found)"]
    assert not path.exists()
