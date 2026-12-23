from __future__ import annotations

import json
import os
import re
import stat
import sys
from pathlib import Path

import pytest

from basicly import lefthook_config
from basicly.hooks import install_hooks, uninstall_hooks
from basicly.legacy_hooks import BACKUP
from tests.git_wiring_harness import (
    GIT_CHECKS,
    HOOKS,
    SPEC,
    head_of,
    hook_env,
    marks,
    run_git,
    stub,
    wired,
)

STAGES = ("pre-commit", "commit-msg", "pre-push", "post-commit", "post-merge")
UV_STUB = '#!/bin/sh\necho "$0 $*" >> "$WIRING_UV"\nexit 1\n'
PERSON = b"#!/bin/sh\nprintf 'person \\377\\n' >> person-output\n"


def _repository(path: Path) -> Path:
    assert run_git(path.parent, "init", "-q", str(path)).returncode == 0
    return path


def _hooks_dir(repo: Path) -> Path:
    return repo / ".git" / "hooks"


def _executable(path: Path, body: bytes, mode: int = 0o755) -> None:
    path.write_bytes(body)
    path.chmod(mode)


def _launcher(stage: str) -> bytes:
    return lefthook_config.render_git_launcher(stage, Path(HOOKS), b"")


def test_backup_moves_the_renamed_launchers_and_prints_each_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repository(tmp_path / "repo")
    directory = _hooks_dir(repo)
    _executable(directory / "pre-commit.old", _launcher("pre-commit"))
    _executable(directory / "post-merge.old", _launcher("post-merge"))
    _executable(directory / "commit-msg.old", PERSON)

    assert install_hooks(repo, ["pre-commit"])[0]

    printed = capsys.readouterr().out
    backup = directory / BACKUP
    assert sorted(path.name for path in backup.iterdir()) == ["post-merge.old", "pre-commit.old"]
    assert (backup / "pre-commit.old").read_bytes() == _launcher("pre-commit")
    assert (directory / "commit-msg.old").read_bytes() == PERSON
    assert "commit-msg.old" not in printed
    assert f"Moved post-merge.old to {BACKUP}/post-merge.old" in printed
    assert f"Moved pre-commit.old to {BACKUP}/pre-commit.old" in printed


def test_backup_leaves_the_chained_and_restored_leftovers_in_place(tmp_path: Path) -> None:
    repo = _repository(tmp_path / "repo")
    directory = _hooks_dir(repo)
    _executable(directory / "pre-commit", PERSON)
    kept = {
        "commit-msg.basicly-foreign": b"#!/bin/sh\necho foreign\n",
        "pre-push.legacy": b"#!/bin/sh\necho legacy\n",
    }
    for name, body in kept.items():
        _executable(directory / name, body)

    assert install_hooks(repo, ["pre-commit"])[0]

    assert (directory / "pre-commit.basicly-original").read_bytes() == PERSON
    for name, body in kept.items():
        assert (directory / name).read_bytes() == body
    assert not (directory / BACKUP).exists()


def test_backup_never_overwrites_an_earlier_backup_of_the_same_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repository(tmp_path / "repo")
    directory = _hooks_dir(repo)
    backup = directory / BACKUP
    backup.mkdir()
    (backup / "pre-commit.old").write_bytes(b"earlier\n")
    (backup / "pre-commit.old.1").write_bytes(b"earlier again\n")
    _executable(directory / "pre-commit.old", _launcher("pre-commit"))

    assert install_hooks(repo, ["pre-commit"])[0]

    assert (backup / "pre-commit.old").read_bytes() == b"earlier\n"
    assert (backup / "pre-commit.old.1").read_bytes() == b"earlier again\n"
    assert (backup / "pre-commit.old.2").read_bytes() == _launcher("pre-commit")
    assert not (directory / "pre-commit.old").exists()
    assert f"Moved pre-commit.old to {BACKUP}/pre-commit.old.2" in capsys.readouterr().out


def test_backup_a_second_install_moves_and_prints_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repository(tmp_path / "repo")
    _executable(_hooks_dir(repo) / "pre-commit.old", _launcher("pre-commit"))
    assert install_hooks(repo, ["pre-commit"])[0]
    capsys.readouterr()

    assert install_hooks(repo, ["pre-commit"])[0]

    assert "Moved" not in capsys.readouterr().out
    assert (_hooks_dir(repo) / BACKUP / "pre-commit.old").read_bytes() == _launcher("pre-commit")


@pytest.mark.parametrize("stage", ["pre-commit", "commit-msg", "post-merge"])
def test_round_trip_puts_the_person_own_hook_back_byte_for_byte(tmp_path: Path, stage: str) -> None:
    repo = _repository(tmp_path / "repo")
    hook = _hooks_dir(repo) / stage
    _executable(hook, PERSON, 0o750)

    assert install_hooks(repo, [stage])[0]
    assert lefthook_config.GIT_HOOK_MARKER.encode() in hook.read_bytes()
    assert install_hooks(repo, [stage])[0]
    assert uninstall_hooks(repo, [stage])[0]

    assert hook.read_bytes() == PERSON
    assert not (hook.parent / f"{stage}.basicly-original").exists()
    if os.name != "nt":
        assert stat.S_IMODE(hook.stat().st_mode) == 0o750
        assert os.access(hook, os.X_OK)


def test_round_trip_removes_the_launcher_when_the_person_had_no_hook(tmp_path: Path) -> None:
    repo = _repository(tmp_path / "repo")
    hook = _hooks_dir(repo) / "pre-commit"

    assert install_hooks(repo, ["pre-commit"])[0]
    assert uninstall_hooks(repo, ["pre-commit"])[0]

    assert not hook.exists()


@pytest.mark.parametrize("stage", STAGES)
@pytest.mark.parametrize(
    "saved",
    [b"", PERSON, b"#!/bin/sh\n# File generated by pre-commit\n"],
    ids=["none", "own", "pre-commit"],
)
def test_handover_launchers_contain_no_uv(stage: str, saved: bytes) -> None:
    launcher = lefthook_config.render_git_launcher(stage, Path(HOOKS), saved).decode()

    assert not re.search(r"\buvx?\b", launcher)
    assert lefthook_config.RUNTIME + '" git' not in launcher
    assert f"echo '{lefthook_config.STALE_KIT}' >&2" in launcher


def _uv_stubbed_env(tmp_path: Path) -> tuple[dict[str, str], Path]:
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name in ("uv", "uvx"):
        _executable(stubs / name, UV_STUB.encode())
    used = tmp_path / "uv-used"
    env = hook_env(tmp_path, WIRING_UV=str(used))
    env["PATH"] = os.pathsep.join((str(stubs), env.get("PATH", "")))
    return env, used


def _old_shape(repo: Path) -> None:
    (repo / lefthook_config.MANAGED_CONFIG).write_text(
        "pre-commit:\n  commands:\n    basicly-dispatch:\n"
        + f"      run: {sys.executable} {HOOKS}/lefthook-runtime.py dispatch\n"
        + "      env:\n        BASICLY_HOOK_SPECS: '"
        + json.dumps([{**SPEC, "id": "older", "script": f"{HOOKS}/older.py"}])
        + "'\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize("stale", ["old-shape-config", "old-kit", "no-run-python"])
def test_handover_a_stale_kit_refuses_the_commit_with_the_hooks_build_message(
    tmp_path: Path, stale: str
) -> None:
    repo = wired(tmp_path, [stub("pre-commit", "older")])
    if stale != "no-run-python":
        _old_shape(repo)
    removed = {"old-kit": GIT_CHECKS, "no-run-python": (lefthook_config.RUN_PYTHON,)}
    for name in removed.get(stale, ()):
        (repo / HOOKS / name).unlink()
    run_git(repo, "add", "-A")
    before = head_of(repo)
    env, used = _uv_stubbed_env(tmp_path)

    done = run_git(repo, "commit", "-m", "chore: older kit", env=env)

    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stderr.splitlines()[0] == lefthook_config.STALE_KIT
    assert "basicly hooks-build" in done.stderr
    assert head_of(repo) == before
    assert marks(tmp_path) == []
    assert not used.exists(), used.read_text(encoding="utf-8")


def test_handover_a_current_config_commits_without_uv(tmp_path: Path) -> None:
    repo = wired(tmp_path, [stub("pre-commit", "current")])
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    run_git(repo, "add", "a.txt")
    before = head_of(repo)
    env, used = _uv_stubbed_env(tmp_path)

    done = run_git(repo, "commit", "-m", "chore: add a", env=env)

    assert done.returncode == 0, done.stdout + done.stderr
    assert head_of(repo) != before
    assert marks(tmp_path) == ["current "]
    assert not used.exists(), used.read_text(encoding="utf-8")
