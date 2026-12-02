from __future__ import annotations

import importlib
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
cli = importlib.import_module("orch_lessons.cli")

T0 = datetime(2026, 11, 18, 19, 0, tzinfo=UTC)
ADD = ("lesson", "add", "--what", "w", "--requirement", "r", "--enforcement", "e", "--record", "x")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    hooks = tmp_path / ".basicly" / "core" / "hooks"
    hooks.mkdir(parents=True)
    shutil.copy(REPO / ".basicly" / "core" / "hooks" / "secret-scan.py", hooks / "secret-scan.py")
    log.init(tmp_path / ".orchestrator" / "lessons")
    return tmp_path


def events(repo: Path) -> list[dict[str, object]]:
    path = repo / ".orchestrator" / "lessons" / log.LOG
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


START = T0.isoformat(timespec="seconds")
AFTER = "2026-11-18T19:30:00.421097Z"
BEFORE = "2026-11-18T18:00:00.000000Z"
SESSION = {"ORCH_SESSION_ID": "s1", "CLAUDE_CODE_SESSION_ID": "s1"}


def _shown(name: str, created: str, labels: list[str], status: str = "open") -> dict[str, object]:
    return {
        "record": name,
        "status": status,
        "fields": {"title": "t", "issue_type": "feature", "labels": labels},
        "dates": {"created": created, "closed": None, "updated": created},
    }


@pytest.fixture
def orchestrator(repo: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, list[str]]:
    store = importlib.import_module("orch_state.store")
    record = importlib.import_module("orch_relay.record")
    store.save(
        repo / ".orchestrator", "s1", {"name": "Orchestrator", "started_at": START}, lambda: T0
    )
    (repo / "proj" / ".git").mkdir(parents=True)
    shown = {
        "kit-new": _shown("kit-new", AFTER, ["orchestration-kit"]),
        "kit-done": _shown("kit-done", AFTER, ["orchestration-kit"], "closed"),
        "kit-old": _shown("kit-old", BEFORE, ["orchestration-kit"]),
        "other-new": _shown("other-new", AFTER, []),
    }
    notes: dict[str, list[str]] = {}

    class Fake:
        def __init__(self, _repo: Path) -> None:
            pass

        def active_records(self) -> list[dict[str, object]]:
            return [{"record": "dev-1", "fields": {"title": "orchestration-record: today"}}]

        def show(self, name: str) -> dict[str, object]:
            if name not in shown:
                raise log.RefusedError(f"the tracker refused: the ledger holds no record {name}")
            return shown[name]

        def comments(self, name: str) -> list[str]:
            return list(notes.get(name, []))

        def notes(self, name: str) -> list[dict[str, object]]:
            day = log.utc_now().date().isoformat()
            held = [f"[goal {day} proj]", *notes.get(name, [])]
            return [{"id": f"{name}#ev-{n}", "text": text} for n, text in enumerate(held)]

        def comment(self, name: str, text: str) -> None:
            notes.setdefault(name, []).append(text)

    monkeypatch.setattr(record, "Tracker", Fake)
    assert cli.run([*ADD, "--scope", "local"], repo, SESSION) == 0
    return notes


@pytest.mark.usefixtures("orchestrator")
def test_end_session_of_an_orchestrator_session_with_no_retro_event_is_refused(repo: Path) -> None:
    with pytest.raises(log.RefusedError, match=r"no retro event on dev-1"):
        cli.run(["lessons", "end-session"], repo, SESSION)
    assert not [e for e in events(repo) if e.get("event") == log.SESSION_END]


@pytest.mark.parametrize(
    ("improvement", "why"),
    [
        ("kit-made-up", "no such record"),
        ("other-new", "no label orchestration-kit"),
        ("kit-old", "created before this session started"),
    ],
)
def test_retro_add_refuses_an_improvement_that_is_not_of_this_session(
    repo: Path, orchestrator: dict[str, list[str]], improvement: str, why: str
) -> None:
    argv = ["retro", "add", "--repo", "proj", "--improvements", f"kit-new,{improvement}"]
    with pytest.raises(log.RefusedError, match=why):
        cli.run([*argv, "--refusals", "1"], repo, SESSION)
    assert orchestrator == {}
    with pytest.raises(log.RefusedError, match=r"no retro event"):
        cli.run(["lessons", "end-session"], repo, SESSION)


def test_a_retro_with_a_new_and_a_delivered_improvement_lets_the_session_end(
    repo: Path, orchestrator: dict[str, list[str]]
) -> None:
    argv = ["retro", "add", "--repo", "proj", "--improvements", "kit-new,kit-done"]
    assert cli.run([*argv, "--refusals", "3"], repo, SESSION) == 0

    (comment,) = orchestrator["dev-1"]
    lines = comment.splitlines()
    assert lines[0].startswith("[retro ") and "Session: Orchestrator (s1)" in lines
    assert "Improvements: proj: kit-new, kit-done" in lines and "Refusals: 3" in lines
    assert cli.run(["lessons", "end-session"], repo, SESSION) == 0


EARLY = "2026-11-18T17:00:00+00:00"
RESTARTED = "2026-11-18T18:30:00+00:00"
SEND = (
    "send",
    "--order",
    "--to",
    "dev",
    "--record",
    "dev-1",
    "--goal",
    "g",
    "--limits",
    "l",
    "--proof",
    "p",
    "--repo",
    "proj",
)


def _previous(repo: Path, flagged: bool, restarted: bool = False) -> None:
    store = importlib.import_module("orch_state.store")
    fields: dict[str, object] = {"name": "Orchestrator", "started_at": EARLY}
    if restarted:
        fields.update({"started_at": RESTARTED, "briefed_at": EARLY})
    if flagged:
        fields["retro_required"] = True
    store.save(repo / ".orchestrator", "s0", fields, lambda: T0)
    store.save(repo / ".orchestrator", "s1", {"briefed_at": START}, lambda: T0)


@pytest.mark.usefixtures("orchestrator")
@pytest.mark.parametrize("restarted", [False, True])
def test_a_previous_session_with_no_retro_locks_send_until_a_retro_names_it(
    repo: Path, restarted: bool
) -> None:
    _previous(repo, flagged=True, restarted=restarted)
    with pytest.raises(log.RefusedError, match=r"--for-session s0"):
        cli.run(list(SEND), repo, SESSION)

    argv = ["retro", "add", "--repo", "proj", "--improvements", "kit-old", "--refusals", "0"]
    assert cli.run([*argv, "--for-session", "s0"], repo, SESSION) == 0
    assert cli.run(list(SEND), repo, SESSION) == 0
    store = importlib.import_module("orch_state.store")
    saved = store.read(store.session_path(repo / ".orchestrator", "s1"))
    assert saved["retro_checked"] == f"s0@{RESTARTED if restarted else EARLY}"


@pytest.mark.usefixtures("orchestrator")
def test_a_resumed_session_writes_the_retro_of_a_session_that_ran_between(repo: Path) -> None:
    store = importlib.import_module("orch_state.store")
    base = repo / ".orchestrator"
    first = {"started_at": "2026-11-18T16:00:00+00:00", "briefed_at": START}
    store.save(base, "s1", {**first, "restarted_at": START}, lambda: T0)
    between = {"name": "Orchestrator", "started_at": EARLY, "retro_required": True}
    store.save(base, "s0", between, lambda: T0)
    with pytest.raises(log.RefusedError, match=r"--for-session s0"):
        cli.run(list(SEND), repo, SESSION)

    argv = ["retro", "add", "--repo", "proj", "--improvements", "kit-old", "--refusals", "0"]
    with pytest.raises(log.RefusedError, match=r"created before this session started"):
        cli.run(argv, repo, SESSION)
    assert cli.run([*argv, "--for-session", "s0"], repo, SESSION) == 0
    assert cli.run(list(SEND), repo, SESSION) == 0

    resumed = {"name": "Orchestrator", "started_at": "2026-11-18T16:30:00+00:00"}
    store.save(base, "s2", {**resumed, "restarted_at": RESTARTED}, lambda: T0)
    with pytest.raises(log.RefusedError, match=r"created before this session started"):
        cli.run([*argv, "--for-session", "s2"], repo, SESSION)


def _retro_note(session: str, stamp: str) -> str:
    retro = importlib.import_module("orch_lessons.retro")
    guard = importlib.import_module("orch_state.relay_guard")
    return retro.text(stamp, guard.SESSION_LINE.format(short=session[:8]), "proj", ["kit-old"], 0)


def test_a_retro_written_before_the_previous_session_resumed_does_not_unlock(
    repo: Path, orchestrator: dict[str, list[str]]
) -> None:
    store = importlib.import_module("orch_state.store")
    base = repo / ".orchestrator"
    resumed = {"name": "Orchestrator", "started_at": "2026-11-18T16:00:00+00:00"}
    store.save(
        base, "sa", {**resumed, "restarted_at": RESTARTED, "retro_required": True}, lambda: T0
    )
    store.save(base, "sb", {"name": "Orchestrator", "started_at": EARLY}, lambda: T0)
    store.save(base, "s1", {"briefed_at": START}, lambda: T0)
    orchestrator["dev-1"] = [_retro_note("sa", "2026-11-18T17:30:00+00:00")]
    with pytest.raises(log.RefusedError, match=r"--for-session sa"):
        cli.run(list(SEND), repo, SESSION)


def test_a_previous_session_that_resumed_after_its_check_locks_again(
    repo: Path, orchestrator: dict[str, list[str]]
) -> None:
    store = importlib.import_module("orch_state.store")
    base = repo / ".orchestrator"
    _previous(repo, flagged=True)
    orchestrator["dev-1"] = [_retro_note("s0", "2026-11-18T18:00:00+00:00")]
    assert cli.run(list(SEND), repo, SESSION) == 0

    store.save(base, "s0", {"restarted_at": "2026-11-18T19:30:00+00:00"}, lambda: T0)
    later = "2026-11-18T20:00:00+00:00"
    store.save(base, "s1", {"restarted_at": later, "briefed_at": later}, lambda: T0)
    with pytest.raises(log.RefusedError, match=r"--for-session s0"):
        cli.run(list(SEND), repo, SESSION)


@pytest.mark.usefixtures("orchestrator")
def test_a_retro_for_a_previous_session_refuses_an_id_filed_after_this_session_started(
    repo: Path,
) -> None:
    _previous(repo, flagged=True)
    argv = ["retro", "add", "--repo", "proj", "--improvements", "kit-new", "--refusals", "0"]
    with pytest.raises(log.RefusedError, match=r"created after the calling session started"):
        cli.run([*argv, "--for-session", "s0"], repo, SESSION)
    with pytest.raises(log.RefusedError, match=r"--for-session s0"):
        cli.run(list(SEND), repo, SESSION)


@pytest.mark.usefixtures("orchestrator")
def test_a_previous_session_from_before_this_kit_does_not_lock(repo: Path) -> None:
    _previous(repo, flagged=False)
    assert cli.run(list(SEND), repo, SESSION) == 0
