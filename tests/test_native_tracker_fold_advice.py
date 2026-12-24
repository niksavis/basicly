from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from basicly import hooks, lefthook_binary, lefthook_config, merge, owned_store
from basicly.catalog import bundled_catalog_root
from tests.git_wiring_harness import hook_env, run_git, wired
from tests.kit_deployment_helpers import _load
from tests.native_hooks import GIT_CHECKS
from tests.test_kit_ledger_freeze import freeze
from tests.test_kit_vault_cli_wiring import LEDGER as VAULT_LEDGER
from tests.test_kit_vault_cli_wiring import VAULT_PREFIX, _configure, vault_clone, vault_write
from tests.test_kit_vault_share import bare
from tests.test_merge_shard_compaction import LEDGER_DIR, WRITER, _append, _git, repo

__all__ = ["bare", "repo"]
FOLD_SPEC = hooks.HookSpec("tracker-fold", "tracker-fold.py", "post-merge", always_run=True)
POSIX_STUBS = pytest.mark.skipif(
    sys.platform == "win32", reason="the uv and uvx stubs are POSIX shell scripts"
)


@pytest.fixture
def native_repo(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
    monkeypatch.setenv("UV_PYTHON", sys.executable)
    monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")
    monkeypatch.setenv("UV_OFFLINE", "1")
    (repo / "basicly.toml").write_text(
        f'[tracker]\nmode = "{owned_store.MODE_OWNED}"\nfold_on_merge = true\n', encoding="utf-8"
    )
    return repo


@pytest.mark.parametrize("manager", ["central", "standalone"])
@pytest.mark.parametrize("custom_hooks", [False, True], ids=["default-hooks", "custom-hooks"])
@pytest.mark.parametrize("pending", [False, True], ids=["empty-ledger", "pending-shard"])
def test_native_post_merge_upgrade_preserves_state_until_explicit_folding(
    native_repo: Path, manager: str, custom_hooks: bool, pending: bool
) -> None:
    repo = native_repo
    directory = repo / ".git" / ("custom-hooks" if custom_hooks else "hooks")
    directory.mkdir(exist_ok=True)
    if custom_hooks:
        _git(repo, "config", "core.hooksPath", ".git/custom-hooks")
    foreign = '#!/bin/sh\nprintf foreign >> "$(git rev-parse --git-path foreign-runs)"\n'
    post_merge = directory / "post-merge"
    post_merge.write_text(
        foreign
        + "# >>> basicly-tracker compact >>>\n"
        + 'printf obsolete >> "$(git rev-parse --git-path obsolete-runs)"\n'
        + "# <<< basicly-tracker compact <<<\n",
        encoding="utf-8",
    )
    post_merge.chmod(0o755)
    if manager == "central":
        destination = repo / ".basicly/core/hooks"
        destination.mkdir(parents=True)
        for name in (
            "lefthook-runtime.py",
            "staged-snapshot.py",
            "tracker-fold.py",
            "engine_pin.py",
            *GIT_CHECKS,
        ):
            shutil.copy2(bundled_catalog_root() / "hooks" / name, destination / name)
        lefthook_binary.sync_binary(repo)
        lefthook_config.sync_config(
            repo,
            [hooks.HookSpec("tracker-fold", "tracker-fold.py", "post-merge", always_run=True)],
            ".basicly/core/hooks",
        )
        assert hooks.install_hooks(repo, ["post-merge"])[0]
    else:
        installer = _load(
            repo / owned_store.KIT_TRACKER_DIR / "install_hook.py",
            f"fold_advice_installer_{repo.parent.name}",
        )
        with (repo.parent / "install.log").open("w", encoding="utf-8") as stream:
            assert (
                installer.install(
                    repo,
                    ledger=repo / LEDGER_DIR,
                    dry_run=False,
                    interpreter=sys.executable,
                    stream=stream,
                )
                == 0
            )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "install tracker hooks")
    if pending:
        _append(repo, "demo-shard", writer=WRITER)
        _git(repo, "add", str(LEDGER_DIR))
        _git(repo, "commit", "-qm", "record pending shard")
    pre_commit = directory / "pre-commit"
    pre_commit.write_text(
        '#!/bin/sh\nprintf checked >> "$(git rev-parse --git-path pre-commit-runs)"\n',
        encoding="utf-8",
    )
    pre_commit.chmod(0o755)
    head = _git(repo, "rev-parse", "HEAD").stdout
    index = _git(repo, "write-tree").stdout
    ledger = {p.name: p.read_bytes() for p in (repo / LEDGER_DIR).glob("*.jsonl")}

    result = _git(repo, "hook", "run", "post-merge")

    assert _git(repo, "rev-parse", "HEAD").stdout == head
    assert _git(repo, "write-tree").stdout == index
    assert {p.name: p.read_bytes() for p in (repo / LEDGER_DIR).glob("*.jsonl")} == ledger
    assert (repo / ".git/foreign-runs").read_text(encoding="utf-8") == "foreign"
    assert not (repo / ".git/pre-commit-runs").exists()
    assert not (repo / ".git/obsolete-runs").exists()
    if not pending:
        assert "pending shards" not in result.stderr
        assert not merge.commit_tracker_state(repo, "demo-shard")
        return
    assert "compact" in result.stderr or "tracker fold" in result.stderr

    assert merge.commit_tracker_state(repo, "demo-shard")
    assert _git(repo, "rev-parse", "HEAD").stdout != head
    assert (repo / ".git/pre-commit-runs").read_text(encoding="utf-8") == "checked"
    assert not list((repo / LEDGER_DIR).glob("pending-*.jsonl"))
    before_ids = {json.loads(line)["id"] for data in ledger.values() for line in data.splitlines()}
    after_ids = {
        json.loads(line)["id"]
        for path in (repo / LEDGER_DIR).glob("*.jsonl")
        for line in path.read_bytes().splitlines()
    }
    assert after_ids == before_ids


@pytest.fixture
def tracker_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    markers = (*vault_write.writers.AGENT_MARKERS, vault_write.writers.CLAUDE_CODE_MARKER)
    for name in ("CI", "BASICLY_TRACKER_EPHEMERAL", "XDG_STATE_HOME", *markers):
        monkeypatch.delenv(name, raising=False)
    state = tmp_path / "state"
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(state))
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "s1")
    return state


def _uv_stubs(tmp_path: Path) -> tuple[dict[str, str], Path]:
    stubs = tmp_path / "uv-stubs"
    stubs.mkdir()
    log = tmp_path / "uv-calls.log"
    for name in ("uv", "uvx"):
        script = stubs / name
        script.write_text(
            f'#!/bin/sh\nprintf "%s\\n" "{name} $*" >> {shlex.quote(str(log))}\n',
            encoding="utf-8",
        )
        script.chmod(0o755)
    env = hook_env(tmp_path, UV=str(stubs / "uv"))
    env["PATH"] = str(stubs) + os.pathsep + env["PATH"]
    return env, log


def _calls(log: Path) -> str:
    return log.read_text(encoding="utf-8") if log.exists() else ""


def _commit_all(repo: Path, message: str) -> None:
    assert run_git(repo, "add", "-A").returncode == 0
    done = run_git(repo, "commit", "-q", "-m", message)
    assert done.returncode == 0, done.stdout + done.stderr


def _merge_side(repo: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    assert run_git(repo, "checkout", "-q", "-b", "side").returncode == 0
    (repo / "side.txt").write_text("side\n", encoding="utf-8")
    _commit_all(repo, "chore: side")
    assert run_git(repo, "checkout", "-q", "main").returncode == 0
    return run_git(repo, "merge", "--no-ff", "-m", "chore: merge side", "side", env=env)


def _assert_stubs_reachable(env: dict[str, str], log: Path) -> None:
    called = subprocess.run(["uvx", "--version"], env=env, check=False)
    assert called.returncode == 0
    assert _calls(log) == "uvx --version\n"


@POSIX_STUBS
@pytest.mark.usefixtures("tracker_state")
def test_post_merge_legacy_fold_hint_starts_no_uv(tmp_path: Path) -> None:
    repo = wired(tmp_path, [FOLD_SPEC])
    (repo / "basicly.toml").write_text("[tracker]\nfold_on_merge = true\n", encoding="utf-8")
    (repo / LEDGER_DIR).mkdir(parents=True, exist_ok=True)
    origin = tmp_path / "origin.git"
    assert run_git(tmp_path, "init", "-q", "--bare", str(origin)).returncode == 0
    assert run_git(repo, "remote", "add", "origin", str(origin)).returncode == 0
    _commit_all(repo, "chore: configure fold on merge")
    assert run_git(repo, "push", "-q", "-u", "origin", "main").returncode == 0
    assert run_git(repo, "remote", "set-head", "origin", "main").returncode == 0
    (repo / LEDGER_DIR / "pending-demo.jsonl").write_text("{}\n", encoding="utf-8")
    _commit_all(repo, "chore: record a pending shard")
    env, log = _uv_stubs(tmp_path)

    merged = _merge_side(repo, env)

    assert merged.returncode == 0, merged.stdout + merged.stderr
    assert "pending shards are unchanged" in merged.stderr
    assert "outside Git hooks" in merged.stderr
    assert _calls(log) == ""
    _assert_stubs_reachable(env, log)


@POSIX_STUBS
def test_post_merge_vault_view_starts_no_uv(
    tmp_path: Path, tracker_state: Path, bare: Path
) -> None:
    repo = wired(tmp_path, [FOLD_SPEC])
    ledger = repo / VAULT_LEDGER
    ledger.mkdir(parents=True)
    _configure(repo, bare)
    assert run_git(repo, "config", "basicly.holder", "test-holder").returncode == 0
    freeze.freeze(ledger, str(bare), VAULT_PREFIX, freeze.fingerprint(ledger))
    _commit_all(repo, "chore: connect the vault")
    clone = vault_clone.locate(tracker_state, str(bare))
    pending = vault_write.vault_pending
    view = pending.vault_lists.folder(clone.folder, pending.vault_lists.PENDING, VAULT_PREFIX)
    view_key = view / pending.KEY_NAME
    env, log = _uv_stubs(tmp_path)
    assert not view_key.exists()

    merged = _merge_side(repo, env)

    assert merged.returncode == 0, merged.stdout + merged.stderr
    assert view_key.is_file(), merged.stderr
    assert "outside Git hooks" not in merged.stderr
    assert "tracker-fold:" not in merged.stderr
    assert _calls(log) == ""
    _assert_stubs_reachable(env, log)
