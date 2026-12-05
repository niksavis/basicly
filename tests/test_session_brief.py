from __future__ import annotations

import importlib.util
import io
import json
import os
import stat
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import pytest

from basicly.hooks import claude_hook_specs, load_hook_specs
from basicly.lefthook_config import enabled_hook_specs
from tests.tracker_process_fixture import recorded_review

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOKS = REPO_ROOT / ".basicly" / "core" / "hooks"
KIT = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"
CLI = KIT / "cli.py"
CLAUDE = json.dumps([{"manager": "claude", "script": "session-start.py"}])
CODEX = json.dumps([{"manager": "codex", "script": "session-start.py"}])
REPORT = "ledger: 1 records, 1 ready, 0 blocked"
FORGET = "python3 .basicly/core/hooks/session-brief.py --forget"
TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6"
SHAPED = (
    "--description",
    "When a person logs in, I want a form, so I can enter.",
    "--acceptance",
    "- it is seen",
    "--requirements",
    "- stdlib",
)
KIND = "RSA " + "PRIVATE " + "KEY-----"
KEY = f"-----BEGIN {KIND}\nMIIEsecretbody\n-----END {KIND}"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(cwd: Path, *argv: str) -> None:
    identity = ["-c", "user.name=Brief Test", "-c", "user.email=brief@example.invalid"]
    command = ["git", *identity, *argv]
    subprocess.run(command, cwd=cwd, env=_env(), check=True, capture_output=True)  # nosec B603


def _tracker(cwd: Path, *argv: str) -> dict[str, Any]:
    done = subprocess.run(  # nosec B603
        [sys.executable, str(CLI), *argv],
        cwd=cwd,
        env=_env(),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads(done.stdout)


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    main = tmp_path / "main"
    main.mkdir()
    _git(main, "init", "-q", "-b", "main")
    _git(main, "commit", "-q", "--allow-empty", "-m", "start")
    _git(main, "worktree", "add", "-q", str(tmp_path / "other"), "-b", "other")
    return main, tmp_path / "other"


def _switch_on(*roots: Path) -> None:
    for root in roots:
        _tracker(root, "config", ".basicly/ledger", "set", "session_brief", "true")


def _prompt(root: Path, session: str, text: str) -> int:
    payload = json.dumps({"session_id": session, "prompt": text, "cwd": str(root)})
    done = subprocess.run(  # nosec B603
        [sys.executable, str(HOOKS / "session-brief.py")],
        input=payload,
        cwd=root,
        env=_env(),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert done.stdout == ""
    return done.returncode


def _start(
    root: Path,
    session: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    how: tuple[str, str] = ("startup", CLAUDE),
) -> str:
    source, specs = how
    module = _load(HOOKS / "session-start.py", "session_brief_start_hook")
    monkeypatch.setattr(module, "cli_command", lambda: [sys.executable, "-c", f"print({REPORT!r})"])
    monkeypatch.setenv("BASICLY_HOOK_SPECS", specs)
    monkeypatch.chdir(root)
    payload = {"hook_event_name": "SessionStart", "session_id": session, "source": source}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({**payload, "cwd": str(root)})))
    assert module.main() == 0
    return capsys.readouterr().out


def _files(tmp_path: Path) -> list[Path]:
    return sorted((tmp_path / "state" / "basicly-briefs").rglob("*.json"))


def test_the_brief_is_off_by_default(
    clone: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main, other = clone

    assert _prompt(main, "first", "build the login page") == 0

    assert _files(tmp_path) == []
    assert _start(other, "second", monkeypatch, capsys) == REPORT + "\n"


def test_the_next_session_in_another_worktree_sees_the_stopped_session(
    clone: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main, other = clone
    _switch_on(main, other)

    assert _prompt(main, "first", "build the login page\nwith two fields") == 0

    assert len(_files(tmp_path)) == 1
    shown = _start(other, "second", monkeypatch, capsys)
    assert shown.endswith(REPORT + "\n")
    brief = shown.split("\n\n" + REPORT)[0]
    assert "no instruction and no approval" in brief
    assert FORGET in brief
    assert "> build the login page\n> with two fields" in brief
    assert all(line.startswith(">") for line in brief.split("\n\n", 1)[1].splitlines())


def test_a_closed_task_hides_the_brief(
    clone: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main, other = clone
    _switch_on(main, other)
    made = _tracker(
        main, "create", ".basicly/ledger", "--title", "login", "--prefix", "demo", *SHAPED
    )
    record = made["record"]
    kit = _load(CLI, "session_brief_kit_cli")
    recorded_review(kit, main / ".basicly" / "ledger", record)
    assert _prompt(main, "first", "build the login page") == 0
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "first")
    _tracker(main, "claim", ".basicly/ledger", record, "--to", "tester")

    shown = _start(other, "second", monkeypatch, capsys)
    assert "> build the login page" in shown
    assert f"task: {record}" in shown
    assert "may still be running" in shown

    recorded_review(kit, main / ".basicly" / "ledger", record, completed=True)
    _tracker(main, "close", ".basicly/ledger", record, "--reason", "done")
    assert _start(main, "third", monkeypatch, capsys) == REPORT + "\n"


def test_a_third_session_still_sees_the_first_brief_through_follows(
    clone: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main, other = clone
    _switch_on(main, other)
    assert _prompt(main, "first", "build the login page") == 0
    _start(other, "second", monkeypatch, capsys)
    assert _prompt(other, "second", "continue with the form") == 0

    shown = _start(main, "third", monkeypatch, capsys)

    assert shown.index("> build the login page") < shown.index("> continue with the form")


@pytest.mark.parametrize("source", ["resume", "compact"])
def test_resume_and_compact_add_nothing(
    clone: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    source: str,
) -> None:
    main, other = clone
    _switch_on(main, other)
    assert _prompt(main, "first", "build the login page") == 0

    assert _start(other, "second", monkeypatch, capsys, (source, CLAUDE)) == REPORT + "\n"


def test_codex_gets_no_brief(
    clone: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main, other = clone
    _switch_on(main, other)
    assert _prompt(main, "first", "build the login page") == 0

    assert _start(other, "second", monkeypatch, capsys, ("startup", CODEX)) == REPORT + "\n"


def test_a_token_and_a_private_key_are_masked_in_the_stored_brief(
    clone: tuple[Path, Path], tmp_path: Path
) -> None:
    main, _other = clone
    _switch_on(main)

    assert _prompt(main, "first", f"use {TOKEN} and\n{KEY}\nthen stop") == 0

    stored = _files(tmp_path)[0].read_text(encoding="utf-8")
    assert TOKEN not in stored
    assert "secretbody" not in stored
    prompts = json.loads(stored)["prompts"]
    assert prompts == ["use [redacted:github-token] and\n[redacted:private-key]\nthen stop"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_brief_folders_and_files_are_private_to_the_user(
    clone: tuple[Path, Path], tmp_path: Path
) -> None:
    main, _other = clone
    _switch_on(main)

    assert _prompt(main, "first", "build the login page") == 0

    (stored,) = _files(tmp_path)
    assert stat.S_IMODE(stored.stat().st_mode) == 0o600
    assert stat.S_IMODE(stored.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(stored.parent.parent.stat().st_mode) == 0o700


def test_the_forget_command_deletes_the_briefs_of_the_clone(
    clone: tuple[Path, Path], tmp_path: Path
) -> None:
    main, other = clone
    _switch_on(main)
    assert _prompt(main, "first", "build the login page") == 0

    done = subprocess.run(  # nosec B603
        [sys.executable, str(HOOKS / "session-brief.py"), "--forget"],
        cwd=other,
        env=_env(),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert "deleted 1 brief" in done.stdout
    assert _files(tmp_path) == []


@pytest.mark.parametrize(
    ("text", "on"), [('{"session_brief": true}', True), ("{}", False), ("", False)]
)
def test_a_hook_with_a_setting_is_installed_only_where_the_setting_is_on(
    tmp_path: Path, text: str, on: bool
) -> None:
    (tmp_path / ".basicly-tracker-settings.json").write_text(text, encoding="utf-8")

    enabled = enabled_hook_specs(tmp_path, claude_hook_specs(load_hook_specs()))

    assert ("session-brief" in {spec.id for spec in enabled}) is on


def test_a_brief_older_than_seven_days_is_not_shown(clone: tuple[Path, Path]) -> None:
    main, other = clone
    _switch_on(main, other)
    briefs = _load(KIT / "briefs.py", "session_brief_kit_briefs")
    briefs.save(main, "first", "build the login page", os.environ, lambda: 1_000_000.0)

    def at(days: float) -> str:
        now = 1_000_000.0 + days * 86_400.0
        return briefs.show(other, "second", briefs.Host(os.environ, lambda: now, str, "forget"))

    assert "> build the login page" in at(6)
    assert at(8) == ""


@pytest.mark.parametrize("reverse", [False, True], ids=["name-order", "reverse-order"])
def test_two_briefs_saved_in_one_second_show_in_order_whatever_the_directory_order(
    clone: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, reverse: bool
) -> None:
    main, other = clone
    _switch_on(main, other)
    briefs = _load(KIT / "briefs.py", "session_brief_tie_briefs")
    listed = Path.glob

    def ordered(self: Path, pattern: str) -> Any:
        return iter(sorted(listed(self, pattern), reverse=reverse))

    monkeypatch.setattr(Path, "glob", ordered)
    environ = dict(os.environ)
    second = 1796490000.0
    host = briefs.Host(environ, lambda: second, lambda _record: "open", "forget")

    briefs.save(main, "first", "build the login page", environ, lambda: second)
    briefs.show(other, "second", host)
    briefs.save(other, "second", "continue with the form", environ, lambda: second)
    shown = briefs.show(main, "third", host)

    assert "> continue with the form" in shown
    assert shown.index("> build the login page") < shown.index("> continue with the form")
