from __future__ import annotations

import io
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

from basicly import hooks, lefthook_config
from tests import kit_modules
from tests.native_hooks import GIT_CHECKS
from tests.test_kit_vault_share import bare
from tests.test_vault_harness_hooks import _frozen

__all__ = ["bare"]

REPO_ROOT = Path(__file__).parent.parent
HOOK_SOURCE = REPO_ROOT / ".basicly" / "core" / "hooks" / "pre-push.py"
KIT_EVENTS = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker" / "events.py"


def _load(path: Path, name: str) -> ModuleType:
    return kit_modules.load(path, name)


hook = _load(HOOK_SOURCE, "pre_push_hook")
events = _load(KIT_EVENTS, "basicly_tracker_kit_events")


def _lock(repo_root: Path, pid: int) -> Path:
    ledger = repo_root / ".basicly" / "ledger"
    ledger.mkdir(parents=True, exist_ok=True)
    path = ledger / events.LOCK_NAME
    path.write_text(json.dumps({"pid": pid, "monotonic": 1.0}), encoding="utf-8")
    return path


def _ignored(relative: str) -> bool:
    return (
        subprocess.run(
            ["git", "check-ignore", "-q", "--no-index", "--", relative],
            cwd=REPO_ROOT,
            check=False,
            capture_output=True,
        ).returncode
        == 0
    )


def test_contention_is_named_when_a_live_writer_holds_the_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "_kit_events", lambda: events)
    with events.LedgerLock(tmp_path / ".basicly" / "ledger"):
        assert hook.ledger_write_in_flight(tmp_path)


def test_a_frozen_ledger_has_no_write_in_flight_so_the_push_goes_on(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "_kit_events", lambda: events)
    root = _frozen(tmp_path, bare)
    assert (root / ".basicly" / "ledger").is_file()

    assert not hook.ledger_write_in_flight(root)


def test_a_frozen_ledger_whose_archive_changed_still_stops_the_push(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "_kit_events", lambda: events)
    root = _frozen(tmp_path, bare)
    extra = root / ".basicly" / "ledger-archive" / "pending-main.jsonl"
    before = extra.read_text(encoding="utf-8") if extra.exists() else ""
    extra.write_text(before + "{}\n", encoding="utf-8")

    with pytest.raises(Exception, match="archived ledger changed"):
        hook.ledger_write_in_flight(root)


def test_a_held_lock_in_an_unfrozen_ledger_is_still_in_flight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "_kit_events", lambda: events)
    with events.LedgerLock(tmp_path / ".basicly" / "ledger"):
        assert (tmp_path / ".basicly" / "ledger").is_dir()
        assert hook.ledger_write_in_flight(tmp_path)


def test_a_quiet_tree_reports_no_holder_without_creating_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "_kit_events", lambda: events)
    assert not hook.ledger_write_in_flight(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_quiet_tree_is_reported_after_the_owner_releases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "_kit_events", lambda: events)
    with events.LedgerLock(tmp_path / ".basicly" / "ledger"):
        assert hook.ledger_write_in_flight(tmp_path)
    assert not hook.ledger_write_in_flight(tmp_path)


@pytest.mark.parametrize("body", ["", "not json", "[]", '{"pid": "4321"}'])
def test_file_content_without_os_ownership_is_not_contention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str
) -> None:
    path = _lock(tmp_path, 4321)
    path.write_text(body, encoding="utf-8")
    monkeypatch.setattr(hook, "_kit_events", lambda: events)
    assert not hook.ledger_write_in_flight(tmp_path)
    assert path.read_text(encoding="utf-8") == body


def test_a_repo_without_the_kit_is_quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _lock(tmp_path, 4321)
    monkeypatch.setattr(hook, "_kit_events", lambda: None)
    assert not hook.ledger_write_in_flight(tmp_path)


def test_the_refusal_names_the_live_ledger_contention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    monkeypatch.setattr(hook, "project_root", lambda: tmp_path)
    monkeypatch.setattr(hook, "ledger_write_in_flight", lambda _root: True)
    monkeypatch.setattr(hook, "run_checks", lambda *_a, **_k: pytest.fail("ran the checks"))

    assert hook.main() == 1

    reported = capsys.readouterr().err
    assert "ledger write is in flight" in reported
    assert "unstaged files are unchanged" in reported
    assert "Your commits" in reported


def test_a_snapshot_run_reads_the_ledger_lock_of_the_real_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout, snapshot = tmp_path / "checkout", tmp_path / "snapshot"
    snapshot.mkdir()
    seen: list[Path] = []
    monkeypatch.setenv("BASICLY_CHECKOUT", str(checkout))
    monkeypatch.setattr(hook, "project_root", lambda: snapshot)
    monkeypatch.setattr(hook, "ledger_write_in_flight", lambda root: seen.append(root) or True)

    assert hook.main() == 1
    assert seen == [checkout]


def test_a_quiet_tree_runs_the_checks_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[tuple[Path, str]] = []
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr(hook, "project_root", lambda: tmp_path)
    monkeypatch.setattr(hook, "ledger_write_in_flight", lambda _root: False)
    monkeypatch.setattr(hook, "run_checks", lambda root, mode: ran.append((root, mode)) or 0)

    assert hook.main() == 0
    assert ran == [(tmp_path, "full")]


LEDGER_FILE = Path(".basicly") / "ledger" / "events-0001.jsonl"
LIVE_APPEND = b'{"seq": 2, "body": "appended while the push ran"}\n'

posix_hooks = pytest.mark.skipif(
    sys.platform == "win32",
    reason="kills the hook by process group, which is POSIX-only; the guard itself is shell",
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(("git", *args), cwd=repo, check=True, capture_output=True)


@pytest.fixture(autouse=True)
def isolated_uv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
    monkeypatch.setenv("UV_PYTHON", sys.executable)
    monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")


def _pushable_repo(tmp_path: Path) -> Path:

    repo = tmp_path / "work"
    (repo / LEDGER_FILE.parent).mkdir(parents=True)
    _git(repo.parent, "init", "-q", "-b", "main", repo.name)
    for key, value in (
        ("user.email", "t@example.invalid"),
        ("user.name", "t"),
        ("commit.gpgsign", "false"),
    ):
        _git(repo, "config", key, value)
    (repo / LEDGER_FILE).write_bytes(b'{"seq": 1}\n')
    scripts = repo / ".basicly/core/hooks"
    scripts.mkdir(parents=True)
    for name in ("lefthook-runtime.py", "staged-snapshot.py", *GIT_CHECKS):
        shutil.copyfile(REPO_ROOT / ".basicly/core/hooks" / name, scripts / name)
    (scripts / "slow.py").write_text(
        f"import pathlib, time\npathlib.Path({str(tmp_path / 'started')!r}).write_text('go')\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    lefthook_config.sync_config(
        repo,
        [hooks.HookSpec("slow", "slow.py", "pre-push", always_run=True)],
        ".basicly/core/hooks",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "one")
    (repo / "other.txt").write_text("second\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "two")
    assert hooks.install_hooks(repo, ["pre-push"])[0]
    (repo / LEDGER_FILE).write_bytes(b'{"seq": 1}\n' + LIVE_APPEND)
    return repo


def _kill_the_hook_mid_run(repo: Path, tmp_path: Path) -> str:

    log = tmp_path / "hook.log"
    refs = subprocess.run(
        ("git", "rev-list", "--max-count=2", "HEAD"),
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    with log.open("wb") as sink:
        process = subprocess.Popen(
            [str(repo / ".git" / "hooks" / "pre-push"), "origin", str(tmp_path / "remote")],
            cwd=repo,
            stdin=subprocess.PIPE,
            stdout=sink,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env={**os.environ, "PRE_COMMIT_HOME": str(tmp_path / "pc-home")},
        )
    assert process.stdin is not None
    process.stdin.write(f"refs/heads/main {refs[0]} refs/heads/main {refs[1]}\n".encode())
    process.stdin.close()
    deadline = time.monotonic() + 60
    while not (tmp_path / "started").exists() and time.monotonic() < deadline:
        assert process.poll() is None, f"the hook exited before it ran: {log.read_text()}"
        time.sleep(0.05)
    assert (tmp_path / "started").exists(), "the pre-push hook never reached its slow hook"
    assert sys.platform != "win32"
    os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=30)
    return log.read_text(encoding="utf-8", errors="ignore")


@posix_hooks
def test_a_kill_mid_push_never_stashes_the_ledger(tmp_path: Path) -> None:
    repo = _pushable_repo(tmp_path)

    output = _kill_the_hook_mid_run(repo, tmp_path)

    assert "Unstaged files detected" not in output
    assert LIVE_APPEND in (repo / LEDGER_FILE).read_bytes()


@posix_hooks
def test_a_kill_mid_push_leaves_a_ledger_only_tree_byte_identical(tmp_path: Path) -> None:
    repo = _pushable_repo(tmp_path)
    before = (repo / LEDGER_FILE).read_bytes()

    output = _kill_the_hook_mid_run(repo, tmp_path)

    assert "Unstaged files detected" not in output
    assert (repo / LEDGER_FILE).read_bytes() == before


@posix_hooks
def test_dirt_outside_the_ledger_is_also_preserved(tmp_path: Path) -> None:
    repo = _pushable_repo(tmp_path)
    (repo / "other.txt").write_text("unstaged\n", encoding="utf-8")

    output = _kill_the_hook_mid_run(repo, tmp_path)

    assert "Unstaged files detected" not in output
    assert (repo / "other.txt").read_text() == "unstaged\n"


def test_a_foreign_pre_push_hook_survives_install_and_uninstall(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    foreign = tmp_path / ".git/hooks/pre-push"
    content = "#!/bin/sh\nexit 0\n"
    foreign.write_text(content, encoding="utf-8")
    foreign.chmod(0o755)
    assert hooks.install_hooks(tmp_path, ["pre-push"])[0]
    assert hooks.uninstall_hooks(tmp_path, ["pre-push"])[0]
    assert foreign.read_text(encoding="utf-8") == content


def test_a_pre_push_hook_without_the_guard_reads_as_not_installed(tmp_path: Path) -> None:
    (tmp_path / ".git" / "hooks").mkdir(parents=True)
    hook_file = tmp_path / ".git" / "hooks" / "pre-push"
    hook_file.write_text("# pre-commit\n", encoding="utf-8")

    assert hooks.missing_hook_installations(tmp_path, ["pre-push"]) == ["pre-push"]

    hook_file.write_text(f"# {hooks.HOOK_MARKER}\n", encoding="utf-8")
    assert hooks.missing_hook_installations(tmp_path, ["pre-push"]) == []


def test_this_repo_ignores_the_ledger_lock_without_hiding_a_real_log() -> None:

    lock = f".basicly/ledger/{events.LOCK_NAME}"
    assert _ignored(lock), f"{lock} is unignored; a status sampled mid-append reads dirty"
    assert not _ignored(".basicly/ledger/events-0002.jsonl"), "the rule widened over the log"


def _repository(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (
        ["init", "-q", "-b", "main"],
        ["config", "user.email", "pusher@example.invalid"],
        ["config", "user.name", "Pusher"],
    ):
        subprocess.run(["git", *args], cwd=repo, check=True)
    shas = []
    for name in ("notes.md", "tool.py"):
        (repo / name).write_text("x\n", encoding="utf-8")
        subprocess.run(["git", "add", name], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", name], cwd=repo, check=True)
        shas.append(
            subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()
        )
    return repo, shas[0], shas[1]


def test_a_push_selects_the_files_its_commits_change(tmp_path: Path) -> None:
    repo, first, second = _repository(tmp_path)

    refs = f"refs/heads/main {second} refs/heads/main {first}\n"

    assert hook.pushed_paths(repo, refs) == ["tool.py"]


def test_a_branch_deletion_pushes_no_file(tmp_path: Path) -> None:
    repo, first, _second = _repository(tmp_path)

    assert hook.pushed_paths(repo, f"(delete) {'0' * 40} refs/heads/old {first}\n") == []


def test_an_unknown_remote_commit_falls_back_to_every_check(tmp_path: Path) -> None:
    repo, _first, second = _repository(tmp_path)

    refs = f"refs/heads/main {second} refs/heads/main {'1' * 40}\n"

    assert hook.pushed_paths(repo, refs) is None


def test_a_local_push_runs_fast_checks_for_the_pushed_files_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, first, second = _repository(tmp_path)
    calls: list[tuple[str, list[str] | None]] = []
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(hook, "project_root", lambda: repo)
    monkeypatch.setattr(hook, "ledger_write_in_flight", lambda _root: False)
    monkeypatch.setattr(
        hook, "run_checks", lambda _root, mode, changed: calls.append((mode, changed)) or 0
    )
    monkeypatch.setattr(
        hook.sys, "stdin", io.StringIO(f"refs/heads/main {second} refs/heads/main {first}\n")
    )

    assert hook.main() == 0
    assert calls == [("fast", ["tool.py"])]


def test_no_ref_line_means_the_pushed_files_are_unknown(tmp_path: Path) -> None:
    repo, _first, _second = _repository(tmp_path)

    assert hook.pushed_paths(repo, "") is None


def test_the_pushed_refs_arrive_through_the_environment_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, first, second = _repository(tmp_path)
    calls: list[list[str] | None] = []
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("BASICLY_PUSH_REFS", f"refs/heads/main {second} refs/heads/main {first}\n")
    monkeypatch.setattr(hook, "project_root", lambda: repo)
    monkeypatch.setattr(hook, "ledger_write_in_flight", lambda _root: False)
    monkeypatch.setattr(
        hook, "run_checks", lambda _root, _mode, changed: calls.append(changed) or 0
    )
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(""))

    assert hook.main() == 0
    assert calls == [["tool.py"]]
