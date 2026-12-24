from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from basicly import hooks
from tests.git_checks_harness import clean_env
from tests.native_hooks import repository

STAGES = ["pre-commit", "commit-msg"]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _reuse() -> ModuleType:
    source = Path(__file__).resolve().parents[1] / ".basicly/core/hooks/check_reuse.py"
    spec = importlib.util.spec_from_file_location("hooks_folder_check_reuse", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.delenv("BASICLY_CHECKOUT", raising=False)
    return repository(tmp_path / "repo")


def test_a_commit_snapshot_reads_a_relative_hooks_folder_of_its_checkout(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _git(repo, "config", "core.hooksPath", ".husky/_").returncode == 0
    (repo / ".husky/_").mkdir(parents=True)
    assert hooks.install_hooks(repo, STAGES)[0]
    snapshot = tmp_path / "tree"
    snapshot.mkdir()
    (snapshot / ".git").write_text(f"gitdir: {(repo / '.git').as_posix()}\n", encoding="utf-8")
    reuse = _reuse()
    digest = reuse.git_hooks_digest(repo)
    assert hooks.missing_hook_installations(snapshot, STAGES) == STAGES

    monkeypatch.setenv("BASICLY_CHECKOUT", str(repo))

    assert hooks.missing_hook_installations(snapshot, STAGES) == []
    assert reuse.git_hooks_digest(snapshot) == digest
    other = repository(tmp_path / "other")
    assert hooks.missing_hook_installations(other, STAGES) == STAGES


@pytest.mark.skipif(sys.platform != "linux", reason="the file system refuses such a name")
def test_a_git_hook_name_that_is_not_utf8_is_part_of_the_digest(repo: Path) -> None:
    reuse = _reuse()
    before = reuse.git_hooks_digest(repo)
    (repo / ".git/hooks" / os.fsdecode(b"note-\xff")).write_bytes(b"x")

    assert reuse.git_hooks_digest(repo) not in {None, before}
