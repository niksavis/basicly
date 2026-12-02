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
goals = importlib.import_module("orch_state.goals")
runner = importlib.import_module("runner")
snapshot = importlib.import_module("orch_pace.snapshot")
pace = importlib.import_module("orch_pace.commands")

NOW = datetime(2026, 11, 29, 18, 30, tzinfo=UTC)
DAY = "2026-11-29"
SESSION = {"ORCH_SESSION_ID": "s1", "CLAUDE_CODE_SESSION_ID": "s1"}
GOAL = "deliver orch goal set"
PROOF = "gh pr list --repo owner/proj --state merged"
SET = ("goal", "set", "--repo", "proj", "--goal", GOAL, "--proof", PROOF)
STATUS = {"proj-12": "open", "proj-13": "in_progress", "proj-9": "closed"}
ORDER = ("send", "--order", "--to", "proj", "--record", "proj-1", "--goal", "g", "--limits", "l")
SEND = (*ORDER, "--proof", "p", "--repo", "proj")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def make_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "proj" / ".git").mkdir(parents=True)
    hooks = tmp_path / ".basicly" / "core" / "hooks"
    hooks.mkdir(parents=True)
    shutil.copy(REPO / ".basicly" / "core" / "hooks" / "secret-scan.py", hooks / "secret-scan.py")
    log.init(tmp_path / ".orchestrator" / "lessons")
    store = importlib.import_module("orch_state.store")
    started = "2026-11-29T18:00:00+00:00"
    fields = {
        "name": "Orchestrator",
        "started_at": started,
        "briefed_at": "2026-11-29T18:01:00+00:00",
    }
    store.save(tmp_path / ".orchestrator", "s1", fields, lambda: NOW)
    monkeypatch.setattr(log, "utc_now", lambda: NOW)
    monkeypatch.setattr(pace, "now_s", lambda: int(NOW.timestamp()))
    monkeypatch.setitem(SESSION, snapshot.DIR_ENV, str(tmp_path / "usage"))
    return tmp_path


@pytest.fixture
def notes(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    return fake_tracker(monkeypatch)


def fake_tracker(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    record = importlib.import_module("orch_relay.record")
    held: list[dict[str, object]] = []

    class Fake:
        def __init__(self, _repo: Path) -> None:
            pass

        def active_records(self) -> list[dict[str, object]]:
            return [{"record": "dev-1", "fields": {"title": "orchestration-record: today"}}]

        def notes(self, _name: str) -> list[dict[str, object]]:
            return list(held)

        def comments(self, _name: str) -> list[str]:
            return [str(note["text"]) for note in held]

        def comment(self, _name: str, text: str) -> None:
            held.append({"id": f"dev-1#ev-{len(held) + 1}", "at": NOW.isoformat(), "text": text})

        def show(self, name: str) -> dict[str, object]:
            if name not in STATUS:
                raise log.RefusedError(f"the tracker refused: the ledger holds no record {name}")
            return {"record": name, "status": STATUS[name]}

    monkeypatch.setattr(record, "Tracker", Fake)
    return held


def answer(
    monkeypatch: pytest.MonkeyPatch, state: str = "confirmed", sign: str | None = None
) -> list[list[str]]:
    calls: list[list[str]] = []

    def call(argv: list[str], _timeout: float) -> object:
        calls.append(argv)
        given = argv[argv.index("--digest") + 1]
        reply = {
            "state": state,
            "digest": sign if sign is not None else given,
            "source": "fake-board",
            "at": "2026-11-29T18:29:00+00:00",
            "words": "yes, this goal",
        }
        return runner.Done(0, json.dumps(reply), "")

    monkeypatch.setattr(runner, "bounded", call)
    return calls


def adapter(repo: Path) -> Path:
    path = repo / ".orchestrator" / "bin" / "confirm"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("fake", encoding="utf-8")
    return path


def test_no_confirmation_source_refuses_and_names_the_remedy(
    repo: Path, notes: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = answer(monkeypatch)

    with pytest.raises(
        log.RefusedError, match=r"no confirmation source at .*bin.confirm.*Install one"
    ):
        cli.run(list(SET), repo, SESSION)

    assert notes == [] and calls == []


@pytest.mark.parametrize(
    "case",
    [
        ("pending", None, 2, None),
        ("refused", None, None, "the owner refused this goal"),
        ("confirmed", "0" * 64, None, "the digest differs"),
        ("maybe", None, None, "the state 'maybe'"),
    ],
)
def test_pending_refused_or_mismatched_answer_writes_no_goal(
    repo: Path,
    notes: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str | None, int | None, str | None],
) -> None:
    state, sign, code, message = case
    adapter(repo)
    answer(monkeypatch, state, sign)

    if message is None:
        assert cli.run(list(SET), repo, SESSION) == code
    else:
        with pytest.raises(log.RefusedError, match=message):
            cli.run(list(SET), repo, SESSION)

    assert notes == []


@pytest.mark.parametrize(
    "case",
    [
        ("true proj", "starts with true"),
        ("echo proj", "starts with echo"),
        ("git -C proj status; true", "shell operator"),
        ("git -C proj log | head", "shell operator"),
        ("git -C proj log $(id)", "shell operator"),
        ("ls proj", "runs ls"),
        ("git -C other status", "does not name the repository proj"),
        ("git -C /srv/work/proj status", "absolute path"),
    ],
)
@pytest.mark.parametrize("action", ["set", "check"])
def test_bad_proof_is_refused(
    repo: Path,
    notes: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str],
    action: str,
) -> None:
    proof, message = case
    adapter(repo)
    calls = answer(monkeypatch)
    argv = ["goal", action, "--repo", "proj", "--goal", GOAL, "--proof", proof]

    with pytest.raises(log.RefusedError, match=message):
        cli.run(argv, repo, SESSION)

    assert notes == [] and calls == []


def test_second_goal_of_the_day_is_refused_and_replace_names_the_replaced_event(
    repo: Path, notes: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter(repo)
    calls = answer(monkeypatch)
    assert cli.run(list(SET), repo, SESSION) == 0
    again = ["goal", "set", "--repo", "proj", "--goal", "a new goal", "--proof", PROOF]

    with pytest.raises(log.RefusedError, match=r"has a goal of today \(dev-1#ev-1\).*--replace"):
        cli.run(again, repo, SESSION)
    assert cli.run([*again, "--replace"], repo, SESSION) == 0

    assert len(notes) == 2 and len(calls) == 2
    assert calls[1][calls[1].index("--replaces") + 1] == "dev-1#ev-1"
    assert str(notes[1]["text"]).startswith(
        f"[goal {DAY} proj replaces dev-1#ev-1]\nGoal: a new goal"
    )
    assert [goal.text for goal in goals.of_day(notes, DAY)] == ["a new goal"]


def test_check_prints_the_digest_that_set_sends_and_writes_nothing(
    repo: Path,
    notes: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    adapter(repo)
    calls = answer(monkeypatch)
    check = ["goal", "check", *SET[2:]]

    assert cli.run(check, repo, SESSION) == 0
    shown = capsys.readouterr().out
    assert notes == [] and calls == []
    assert cli.run(list(SET), repo, SESSION) == 0

    sign = calls[0][calls[0].index("--digest") + 1]
    assert f"Digest: {sign}" in shown.splitlines()
    assert "no goal was written" in shown
    with pytest.raises(log.RefusedError, match=r"has a goal of today.*--replace"):
        cli.run(check, repo, SESSION)
    assert cli.run([*check, "--replace"], repo, SESSION) == 0
    assert "replaces dev-1#ev-1" in capsys.readouterr().out
    assert len(calls) == 1 and len(notes) == 1


def test_check_without_a_confirmation_source_refuses_like_set(
    repo: Path, notes: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = answer(monkeypatch)

    with pytest.raises(log.RefusedError, match=r"no confirmation source at .*bin.confirm"):
        cli.run(["goal", "check", *SET[2:]], repo, SESSION)

    assert notes == [] and calls == []


def test_replace_with_no_goal_of_today_is_refused(
    repo: Path, notes: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter(repo)
    answer(monkeypatch)

    with pytest.raises(log.RefusedError, match="no goal of today to replace"):
        cli.run([*SET, "--replace"], repo, SESSION)

    assert notes == []


def test_confirmed_goal_is_written_and_briefed(
    repo: Path,
    notes: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = adapter(repo)
    calls = answer(monkeypatch)

    assert cli.run(list(SET), repo, SESSION) == 0
    notes.append({"id": "dev-1#ev-2", "at": NOW.isoformat(), "text": "[handover later] goal"})
    capsys.readouterr()
    assert cli.run(["brief"], repo, SESSION) == 0

    sign = goals.digest("proj", DAY, GOAL, PROOF)
    assert calls == [
        [
            str(path),
            "goal",
            "--repo",
            "proj",
            "--day",
            DAY,
            "--goal",
            GOAL,
            "--proof",
            PROOF,
            "--digest",
            sign,
        ]
    ]
    lines = str(notes[0]["text"]).splitlines()
    assert lines[0] == f"[goal {DAY} proj]"
    assert f"Digest: {sign}" in lines and "Words: yes, this goal" in lines
    shown = capsys.readouterr().out
    assert f"goals of today (1):\n- proj: {GOAL} | proof: {PROOF} | state: set" in shown
    assert shown.index("goals of today") < shown.index("owner items")


@pytest.mark.parametrize(
    "done",
    [
        runner.Done(1, "", "board is down"),
        runner.Done(0, "not json", ""),
        runner.Done(0, json.dumps({"state": "confirmed", "extra": 1}), ""),
    ],
)
def test_a_failed_or_malformed_reply_writes_no_goal(
    repo: Path,
    notes: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    done: object,
) -> None:
    adapter(repo)
    monkeypatch.setattr(runner, "bounded", lambda _argv, _timeout: done)

    with pytest.raises(log.RefusedError, match="no goal was written"):
        cli.run(list(SET), repo, SESSION)

    assert notes == []


def test_a_reply_with_a_line_separator_cannot_add_a_proof_line(
    repo: Path, notes: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter(repo)

    def call(argv: list[str], _timeout: float) -> object:
        reply = {
            "state": "confirmed",
            "digest": argv[argv.index("--digest") + 1],
            "source": "fake-board",
            "at": "2026-11-29T18:29:00+00:00",
            "words": "yes\u2028Proof: git -C proj push",
        }
        return runner.Done(0, json.dumps(reply), "")

    monkeypatch.setattr(runner, "bounded", call)

    with pytest.raises(log.RefusedError, match="no usable words"):
        cli.run(list(SET), repo, SESSION)

    assert notes == []
    twice = {
        "id": "e",
        "text": f"[goal {DAY} proj]\nGoal: g\nProof: {PROOF}\nProof: git -C proj push",
    }
    assert [goal.proof for goal in goals.of_day([twice], DAY)] == [PROOF]


def _session_adapter(repo: Path) -> Path:
    ran = repo / "adapter-ran"
    path = repo / ".orchestrator" / "bin" / "session"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\ntouch {ran}\n", encoding="utf-8")
    path.chmod(0o755)
    return ran


def _start(repo: Path) -> list[str]:
    argv = ["start", "--vendor", "claude", "--role", "worker", "--name", "proj-fix"]
    return [*argv, "--dir", str(repo / "proj"), "--repo", "proj"]


@pytest.mark.parametrize("command", ["orch send --order", "orch start --role worker"])
def test_an_order_or_a_start_with_no_goal_of_today_is_refused_by_name(
    repo: Path, notes: list[dict[str, object]], command: str
) -> None:
    ran = _session_adapter(repo)
    argv = list(SEND) if command.startswith("orch send") else _start(repo)

    with pytest.raises(
        log.RefusedError,
        match=rf"{command} refuses proj: it has no goal of today.*orch goal set --repo proj",
    ):
        cli.run(argv, repo, SESSION)

    assert notes == [] and not ran.exists()


def test_a_worker_start_without_repo_is_refused_before_the_adapter_runs(
    repo: Path, notes: list[dict[str, object]]
) -> None:
    ran = _session_adapter(repo)

    with pytest.raises(log.RefusedError, match=r"name the project with --repo NAME"):
        cli.run(_start(repo)[:-2], repo, SESSION)

    assert notes == [] and not ran.exists()


def test_a_project_with_a_goal_of_today_passes_and_logs_no_exempt_use(
    repo: Path, notes: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter(repo)
    real = runner.bounded
    answer(monkeypatch)
    ran = _session_adapter(repo)
    assert cli.run(list(SET), repo, SESSION) == 0
    monkeypatch.setattr(runner, "bounded", real)

    assert cli.run(list(SEND), repo, SESSION) == 0
    assert cli.run(_start(repo), repo, SESSION) == 0

    assert len(notes) == 1 and ran.exists()


def test_a_repair_order_passes_and_orch_brief_counts_the_exempt_use(
    repo: Path, notes: list[dict[str, object]], capsys: pytest.CaptureFixture[str]
) -> None:
    repair = [*SEND, "--purpose", "repair", "--purpose-record", "proj-12"]

    assert cli.run(repair, repo, SESSION) == 0
    assert cli.run(["brief"], repo, SESSION) == 0

    assert str(notes[0]["text"]).splitlines() == [
        f"[exempt {DAY} proj repair proj-12]",
        "Command: orch send --order",
        "Use: 1 of 3",
    ]
    shown = capsys.readouterr().out
    assert "exempt uses of today (1 of 3):\n- proj: repair for proj-12 (dev-1#ev-1)" in shown


def test_a_fourth_exempt_use_in_one_day_is_refused_and_names_orch_goal_set(
    repo: Path, notes: list[dict[str, object]]
) -> None:
    _session_adapter(repo)
    stop = ["--purpose", "stop", "--purpose-record", "proj-13"]
    assert cli.run([*SEND, *stop], repo, SESSION) == 0
    assert cli.run([*_start(repo), *stop], repo, SESSION) == 0
    assert cli.run([*SEND, *stop], repo, SESSION) == 0

    with pytest.raises(
        log.RefusedError,
        match=r"fourth exempt use today: 3 were used.*"
        r"orch goal set --repo proj --goal TEXT --proof COMMAND$",
    ):
        cli.run([*SEND, *stop], repo, SESSION)

    assert [str(note["text"]).splitlines()[2] for note in notes] == [
        "Use: 1 of 3",
        "Use: 2 of 3",
        "Use: 3 of 3",
    ]


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--purpose", "repair"], "without --purpose-record"),
        (["--purpose", "repair", "--purpose-record", "proj-9"], "proj-9: it is no open record"),
        (["--purpose", "stop", "--purpose-record", "proj-77"], "proj-77: it is no open record"),
    ],
)
def test_an_exempt_use_with_no_open_record_is_refused_and_not_counted(
    repo: Path, notes: list[dict[str, object]], extra: list[str], message: str
) -> None:
    with pytest.raises(log.RefusedError, match=message):
        cli.run([*SEND, *extra], repo, SESSION)

    assert notes == []
