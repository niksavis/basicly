from __future__ import annotations

import os
from pathlib import Path

import pytest

from basicly import hooks, lefthook_binary, lefthook_config
from basicly.git_launchers import Choice
from basicly.legacy_hooks import BACKUP
from basicly.scaffolds import DIST_SOURCE, UVX_COMMAND
from tests.git_launchers_fixture import (
    CALLS,
    PERSON,
    STAGES,
    executable,
    git,
    held,
    lefthook_run,
    make_repo,
)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path / "repo")


@pytest.mark.parametrize("own", [CALLS, PERSON], ids=["calls-lefthook", "own-hook"])
def test_a_backup_moves_a_hook_that_was_kept_before_and_then_finds_none(
    repo: Path, own: bytes
) -> None:
    folder = repo / ".git/hooks"
    executable(folder / "commit-msg", own)
    assert hooks.install_hooks(repo, STAGES, choice=Choice(keep=["commit-msg"]))[0]

    assert hooks.install_hooks(repo, STAGES, choice=Choice(back_up=["commit-msg"]))[0]

    assert (folder / BACKUP / "commit-msg.basicly-original").read_bytes() == own
    assert not (folder / "commit-msg.basicly-original").exists()
    assert git(repo, "commit", "-m", "chore: allowed").returncode == 0
    assert not (repo / "person-output").exists()
    before = held(repo)
    done, message = hooks.install_hooks(repo, STAGES, choice=Choice(back_up=["commit-msg"]))
    assert not done
    assert "no hook to back up in commit-msg" in message
    assert held(repo) == before


def test_the_question_says_that_an_earlier_kept_hook_moves_too(repo: Path) -> None:
    folder = repo / ".git/hooks"
    executable(folder / "commit-msg.basicly-original", CALLS)
    for stage in STAGES:
        executable(folder / stage, CALLS)

    done, message = hooks.install_hooks(repo, STAGES)

    assert not done
    assert "The hook that you kept before moves too in: commit-msg.\n" in message


def test_a_backup_leaves_a_saved_hook_with_a_tracker_block(repo: Path) -> None:
    folder = repo / ".git/hooks"
    block = b"# >>> basicly-tracker claim >>>\nexit 1\n# <<< basicly-tracker claim <<<\n"
    executable(folder / "commit-msg", PERSON + block)
    assert hooks.install_hooks(repo, STAGES)[0]
    executable(folder / "commit-msg", CALLS)

    assert hooks.install_hooks(repo, STAGES, choice=Choice(back_up=["commit-msg"]))[0]

    assert (folder / BACKUP / "commit-msg").read_bytes() == CALLS
    assert git(repo, "commit", "-m", "chore: allowed").returncode == 0
    assert (repo / "person-output").is_file()


def test_the_printed_command_runs_the_basicly_that_knows_the_options(repo: Path) -> None:
    pin = repo / lefthook_config.MANAGED_CONFIG
    old = "https://example.invalid/v0.1.0/basicly-0.1.0-py3-none-any.whl"
    pin.write_text(pin.read_text(encoding="utf-8").replace(DIST_SOURCE, old), encoding="utf-8")
    assert old in lefthook_binary.build_command(repo)
    executable(repo / ".git/hooks/pre-commit", CALLS)

    done, message = hooks.install_hooks(repo, STAGES)

    assert not done
    assert old not in message
    assert f"\n{UVX_COMMAND} hooks-build --back-up pre-commit\n" in message
    assert f"\n{UVX_COMMAND} hooks-build --keep pre-commit" in message


@pytest.mark.parametrize("written", ["by-lefthook", "by-a-person"])
def test_a_kept_hook_that_starts_lefthook_leaves_the_launchers(repo: Path, written: str) -> None:
    folder = repo / ".git/hooks"
    binary = lefthook_binary.binary_path(repo).as_posix()
    if written == "by-lefthook":
        lefthook_run(repo)
    else:
        for stage in STAGES:
            body = f'#!/bin/sh\nexec "{binary}" run {stage} "$@"\n'
            executable(folder / stage, body.encode())
    (repo / ".git/info/lefthook.checksum").unlink(missing_ok=True)
    assert hooks.install_hooks(repo, STAGES, choice=Choice(keep=STAGES))[0]
    before = held(repo)

    refused = git(repo, "commit", "-m", "refused")
    done = git(repo, "commit", "-m", "chore: allowed")

    assert refused.returncode != 0
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Usage" not in done.stdout + done.stderr
    assert held(repo) == before
    assert hooks.missing_hook_installations(repo, STAGES) == []


def test_a_kept_hook_of_a_push_gets_the_refs_for_the_checks_that_it_starts(
    repo: Path, tmp_path: Path
) -> None:
    executable(repo / ".git/hooks/pre-push", b'#!/bin/sh\nprintf %s "$BASICLY_PUSH_REFS" > refs\n')
    assert hooks.install_hooks(repo, [*STAGES, "pre-push"])[0]
    assert git(repo, "commit", "-m", "chore: pushed").returncode == 0
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    assert git(tmp_path, "init", "-q", "--bare", "origin.git").returncode == 0

    git(repo, "push", str(tmp_path / "origin.git"), "HEAD:refs/heads/main")

    assert head in (repo / "refs").read_text(encoding="utf-8")


@pytest.mark.skipif(os.name == "nt", reason="a symlink needs a right on Windows")
def test_a_backup_of_a_relative_symlink_still_reaches_its_hook(repo: Path) -> None:
    folder = repo / ".git/hooks"
    executable(repo / "own-hook", CALLS)
    (folder / "commit-msg").symlink_to("../../own-hook")

    assert hooks.install_hooks(repo, STAGES, choice=Choice(back_up=["commit-msg"]))[0]

    assert (folder / BACKUP / "commit-msg").read_bytes() == CALLS
    assert (repo / "own-hook").read_bytes() == CALLS
    assert not (folder / "commit-msg").is_symlink()
