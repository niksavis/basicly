from __future__ import annotations

import importlib
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".basicly" / "core" / "kit" / "orch"))

approvals = importlib.import_module("orch_relay.approvals")
log = importlib.import_module("orch_lessons.log")


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.on_sleep: list = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        while self.on_sleep:
            self.on_sleep.pop(0)()


@pytest.fixture
def world(tmp_path: Path) -> SimpleNamespace:
    lane = tmp_path / "lane"
    lane.mkdir()
    clock = Clock()
    asker = approvals.Asker(tmp_path / "store", "s-1", "app-x1", lane, 5, clock, clock.sleep)
    return SimpleNamespace(lane=lane, base=tmp_path / "store", clock=clock, asker=asker)


def _answer_on_first_wait(world: SimpleNamespace, given: str, reason: str = "") -> None:
    def answer() -> None:
        (found,) = approvals.waiting(world.base)
        approvals.answer(world.base, str(found["id"]), given, reason)

    world.clock.on_sleep.append(answer)


@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_an_allowed_write_in_the_lane_comes_back_with_its_input(
    world: SimpleNamespace, tool: str
) -> None:
    given = {"file_path": str(world.lane / "a.txt"), "content": "x"}
    _answer_on_first_wait(world, "allow")

    result = approvals.ask(world.asker, tool, given)

    assert result == {"behavior": "allow", "updatedInput": given}
    (question,) = approvals.questions(world.base)
    assert question["status"] == "allow"
    assert question["path"] == str((world.lane / "a.txt").resolve())


def test_a_denied_write_comes_back_with_the_orchestrator_reason(world: SimpleNamespace) -> None:
    _answer_on_first_wait(world, "deny", "not in scope")

    result = approvals.ask(world.asker, "Write", {"file_path": "b.txt", "content": "x"})

    assert result["behavior"] == "deny"
    assert "not in scope" in str(result["message"])
    assert approvals.waiting(world.base) == []


def test_no_answer_within_the_wait_is_a_deny_and_takes_no_late_answer(
    world: SimpleNamespace,
) -> None:
    result = approvals.ask(world.asker, "Write", {"file_path": "c.txt", "content": "x"})

    assert result["behavior"] == "deny"
    assert "within 5 s" in str(result["message"])
    (question,) = approvals.questions(world.base)
    assert question["status"] == "timed-out"
    with pytest.raises(log.RefusedError, match="timed-out"):
        approvals.answer(world.base, str(question["id"]), "allow", "")


@pytest.mark.parametrize(
    ("tool", "given", "named"),
    [
        ("Bash", {"command": "git push"}, "'Bash' is not asked"),
        ("Write", {"file_path": "/etc/passwd", "content": "x"}, "is outside"),
        ("Edit", {"file_path": "../escape.txt", "old_string": "", "new_string": "x"}, "is outside"),
        ("Write", {"content": "x"}, "no file_path"),
        ("Write", "not an object", "no input object"),
        ("Write", {"file_path": ".claude/settings.json", "content": "{}"}, "stays with the person"),
        (
            "Edit",
            {"file_path": ".git/hooks/pre-commit", "new_string": "x"},
            "stays with the person",
        ),
        ("Write", {"file_path": "lefthook.yml", "content": "x"}, "stays with the person"),
        (
            "Write",
            {"file_path": ".basicly/core/hooks/a.py", "content": "x"},
            "stays with the person",
        ),
        (
            "Write",
            {"file_path": ".github/workflows/ci.yml", "content": "x"},
            "stays with the person",
        ),
    ],
)
def test_a_request_outside_the_slice_is_denied_and_writes_no_question(
    world: SimpleNamespace, tool: str, given: object, named: str
) -> None:
    result = approvals.ask(world.asker, tool, given)

    assert result["behavior"] == "deny"
    assert named in str(result["message"])
    assert "approval" in str(result["message"])
    assert approvals.questions(world.base) == []


def test_a_symlink_out_of_the_lane_is_outside(world: SimpleNamespace, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (world.lane / "link").symlink_to(outside)

    result = approvals.ask(world.asker, "Write", {"file_path": "link/x.txt", "content": "x"})

    assert "is outside" in str(result["message"])
    assert approvals.questions(world.base) == []


def test_an_answer_is_good_once_and_names_a_real_question(world: SimpleNamespace) -> None:
    def twice() -> None:
        (found,) = approvals.waiting(world.base)
        approvals.answer(world.base, str(found["id"]), "deny", "")
        with pytest.raises(log.RefusedError, match="good once"):
            approvals.answer(world.base, str(found["id"]), "allow", "")

    world.clock.on_sleep.append(twice)

    assert approvals.ask(world.asker, "Write", {"file_path": "d.txt"})["behavior"] == "deny"
    with pytest.raises(log.RefusedError, match="not a question id"):
        approvals.answer(world.base, "../../x", "allow", "")
    with pytest.raises(log.RefusedError, match="no question"):
        approvals.answer(world.base, "0" * 12, "allow", "")


def test_the_server_speaks_mcp_and_returns_one_text_block(world: SimpleNamespace) -> None:
    call = {"tool_name": "Bash", "input": {"command": "rm -rf x"}, "tool_use_id": "toolu_1"}
    lines = [
        json.dumps({
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {"protocolVersion": "2025-11-25"},
        }),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
        "not json",
        json.dumps({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "approve", "arguments": call},
        }),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "server/discover"}),
    ]
    out = io.StringIO()

    approvals.serve(world.asker, lines, out)

    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [reply["id"] for reply in replies] == [0, 1, 2, 3]
    assert replies[0]["result"]["protocolVersion"] == "2025-11-25"
    assert replies[1]["result"]["tools"][0]["name"] == "approve"
    (block,) = replies[2]["result"]["content"]
    assert block["type"] == "text"
    assert "structuredContent" not in replies[2]["result"]
    assert json.loads(block["text"])["behavior"] == "deny"
    assert replies[3]["error"]["code"] == -32601


def test_answer_runs_only_in_the_orchestrator_session(world: SimpleNamespace) -> None:
    world.base.mkdir()
    args = SimpleNamespace(action="answer", id="0" * 12, answer="allow", reason="")
    environ = {"ORCH_STATE_ROOT": str(world.base), "CLAUDE_CODE_SESSION_ID": "worker-1"}

    with pytest.raises(log.RefusedError, match="runs only in the session named Orchestrator"):
        approvals.run(args, world.lane, environ)


def test_the_record_comment_names_the_path_inside_the_lane_only(world: SimpleNamespace) -> None:
    _answer_on_first_wait(world, "allow")
    approvals.ask(world.asker, "Write", {"file_path": "docs/a.txt", "content": "x"})
    (question,) = approvals.questions(world.base)

    text = approvals.answered(question, "allow", "ok", "Session: Orchestrator (abc)")

    assert "Write docs/a.txt in the lane: allow by the Orchestrator, reason: ok." in text
    assert str(world.lane) not in text


class Ledger:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.comments: list[tuple[Path, str, str]] = []

    def __call__(self, repo: Path) -> Ledger:
        self.repo = repo
        return self

    def comment(self, record: str, text: str) -> None:
        if self.fail:
            raise log.RefusedError("the ledger holds no record app-x1")
        self.comments.append((self.repo, record, text))


def _orchestrator(world: SimpleNamespace, tmp_path: Path) -> dict[str, str]:
    sessions = world.base / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "orch-1.json").write_text(json.dumps({"name": "Orchestrator"}), encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / ".basicly" / "core" / "hooks").mkdir(parents=True)
    return {"ORCH_STATE_ROOT": str(world.base), "CLAUDE_CODE_SESSION_ID": "orch-1"}


def _waiting_question(world: SimpleNamespace, repo: Path) -> str:
    asker = approvals.Asker(world.base, "s-1", "app-x1", world.lane, 0, repo=repo)
    approvals.ask(asker, "Write", {"file_path": "a.txt", "content": "x"})
    (question,) = approvals.questions(world.base)
    folder = world.base / "approvals"
    (folder / f"{question['id']}.answer.json").unlink()
    again = {**question, "status": "waiting", "expires": question["expires"] + 600}
    (folder / f"{question['id']}.json").write_text(json.dumps(again), encoding="utf-8")
    return str(question["id"])


def test_the_answer_comment_goes_to_the_repository_of_the_question(
    world: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    environ = _orchestrator(world, tmp_path)
    repo = tmp_path / "project"
    ident = _waiting_question(world, repo)
    monkeypatch.setattr(approvals.log, "scanner", lambda _repo: lambda _text: None)
    ledger = Ledger()
    args = SimpleNamespace(action="answer", id=ident, answer="allow", reason="ok")

    code = approvals.run(args, tmp_path / "elsewhere", environ, ledger)

    assert code == 0
    assert [(r, rec) for r, rec, _ in ledger.comments] == [(repo, "app-x1")]


def test_a_failed_comment_says_the_answer_stands_and_exits_by_name(
    world: SimpleNamespace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    environ = _orchestrator(world, tmp_path)
    ident = _waiting_question(world, tmp_path / "project")
    monkeypatch.setattr(approvals.log, "scanner", lambda _repo: lambda _text: None)
    args = SimpleNamespace(action="answer", id=ident, answer="deny", reason="")

    code = approvals.run(args, tmp_path / "elsewhere", environ, Ledger(fail=True))

    shown = capsys.readouterr()
    assert code == approvals.COMMENT_FAILED
    assert f"answer: deny on question {ident} is written and in force" in shown.out
    assert "the answer stands, but the comment on app-x1" in shown.err
    assert (world.base / "approvals" / f"{ident}.answer.json").exists()


def test_an_answer_that_lands_at_the_deadline_is_kept_not_lost(world: SimpleNamespace) -> None:
    asker = approvals.Asker(
        world.base, "s-1", "app-x1", world.lane, approvals.POLL, world.clock, world.clock.sleep
    )
    _answer_on_first_wait(world, "allow")

    result = approvals.ask(asker, "Write", {"file_path": "late.txt", "content": "x"})

    assert result["behavior"] == "allow"
    (question,) = approvals.questions(world.base)
    assert question["status"] == "allow"


def test_an_expired_question_no_longer_waits_and_takes_no_answer(
    world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    ident = _waiting_question(world, world.lane)
    later = approvals.time.time() + 10_000
    monkeypatch.setattr(approvals.time, "time", lambda: later)

    assert approvals.waiting(world.base) == []
    with pytest.raises(log.RefusedError, match="expired"):
        approvals.answer(world.base, ident, "allow", "")
