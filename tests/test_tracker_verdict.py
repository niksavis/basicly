from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from basicly import cli, tracker_verdict

REPO = Path(__file__).resolve().parents[1]
KIT = REPO / ".basicly" / "core" / "kit" / "tracker"
HEAD_A = "a" * 40
HEAD_B = "b" * 40
DIFF = "diff --git a/x.txt b/x.txt\n--- a/x.txt\n+++ b/x.txt\n@@ -1 +1 @@\n-old\n+{}\n"
RUNS = [
    {"databaseId": 11, "name": "quality-gates", "status": "completed", "conclusion": "success"},
    {"databaseId": 12, "name": "basicly", "status": "completed", "conclusion": "success"},
]
MARKERS = ("CLAUDECODE", "CODEX_THREAD_ID", "COPILOT_AGENT_SESSION_ID", "BR_AGENT_NAME", "AI_AGENT")


class World:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.monkeypatch = monkeypatch
        self.calls: list[list[str]] = []
        self.comments: list[dict[str, Any]] = []
        self.holder = "builder"
        self.reviewer = "reviewer"
        self.pull(HEAD_A, "new")
        for marker in MARKERS:
            monkeypatch.delenv(marker, raising=False)
        monkeypatch.setattr(tracker_verdict, "_rules", lambda _root: _kit("verdict_merge"))
        monkeypatch.setattr(
            tracker_verdict, "_writer", lambda _root: _kit("writers").writer_class(os.environ)
        )
        monkeypatch.setattr(tracker_verdict, "gh", self.gh)
        monkeypatch.setattr(tracker_verdict, "git_diff", lambda _pr, _view: self.diff)
        monkeypatch.setattr(tracker_verdict, "_record", self.record)
        monkeypatch.setattr(tracker_verdict, "_comment", self.comment)
        monkeypatch.setattr(tracker_verdict.tracker, "holder_name", lambda _root: self.reviewer)

    def pull(self, head: str, line: str, commits: list | None = None, runs: list = RUNS) -> None:
        self.head, self.diff, self.commits, self.runs = head, DIFF.format(line), commits or [], runs

    def gh(self, *argv: str) -> str:
        self.calls.append(list(argv))
        if argv[:2] == ("pr", "view"):
            return json.dumps({
                "headRefOid": self.head,
                "baseRefOid": "c" * 40,
                "baseRefName": "main",
                "commits": self.commits,
            })
        if argv[:2] == ("run", "list"):
            return json.dumps(self.runs)
        return ""

    def record(self, _root: Path, _record: str) -> dict[str, Any]:
        return {"comment_log": list(self.comments), "holder": {"name": self.holder}}

    def comment(self, _root: Path, _record: str, text: str) -> None:
        self.comments.append({"text": text})

    def verdict(self, given: str, reviewer: str = "reviewer", notes: str = "") -> dict:
        self.reviewer = reviewer
        return tracker_verdict.verdict(REPO, "acme-1", "7", given, notes)

    def merge(self) -> dict:
        self.reviewer = "someone-else"
        return tracker_verdict.merge(REPO, "acme-1", "7")

    def entries(self, tag: str) -> list[dict]:
        return [
            json.loads(c["text"][len(tag) :]) for c in self.comments if c["text"].startswith(tag)
        ]

    def merged(self) -> bool:
        return any(call[:2] == ["pr", "merge"] for call in self.calls)


def _kit(name: str) -> Any:
    module_name = f"test_verdict_kit_{name}"
    if module_name in sys.modules:
        return sys.modules[module_name]
    spec = importlib.util.spec_from_file_location(module_name, KIT / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    return World(monkeypatch)


def _sha(line: str) -> str:
    return hashlib.sha256(DIFF.format(line).encode("utf-8")).hexdigest()


def test_a_verdict_carries_the_diff_sha256_of_the_pull_request(world: World) -> None:
    world.verdict("PASS")

    (entry,) = world.entries("[verdict] ")
    assert (entry["diff_sha256"], entry["head"], entry["reviewer"]) == (
        _sha("new"),
        HEAD_A,
        "reviewer",
    )


def test_a_verdict_on_an_older_diff_sha256_refuses_the_merge(world: World) -> None:
    world.verdict("PASS")
    world.pull(HEAD_B, "newer")

    with pytest.raises(ValueError, match="verdict is void") as refused:
        world.merge()

    assert _sha("new") in str(refused.value)
    assert _sha("newer") in str(refused.value)
    assert not world.merged()


def test_a_whitespace_only_indentation_change_after_the_verdict_refuses_the_merge(
    world: World,
) -> None:
    world.verdict("PASS")
    world.pull(HEAD_B, "    new")

    with pytest.raises(ValueError, match="verdict is void"):
        world.merge()

    assert _sha("new") != _sha("    new")
    assert not world.merged()


def test_the_merge_writes_a_decision_entry_with_each_field(world: World) -> None:
    world.verdict("PASS+NOTES", notes="rename one test")

    report = world.merge()

    (decision,) = world.entries("[merge decision] ")
    assert decision == {
        "pr": "7",
        "head": HEAD_A,
        "diff_sha256": _sha("new"),
        "verdict": "PASS+NOTES",
        "notes": "rename one test",
        "reviewer": "reviewer",
        "builder": "builder",
        "writer": "operator",
        "ci_runs": ["11", "12"],
        "command": f"gh pr merge 7 --merge --match-head-commit {HEAD_A}",
    }
    assert ["pr", "merge", "7", "--merge", "--match-head-commit", HEAD_A] in world.calls
    assert world.calls[-2][:4] == ["run", "list", "--commit", HEAD_A]
    assert "builder builder" in report["summary"]


@pytest.mark.parametrize("flag", ["--admin", "--squash", "--delete-branch", "--force", "--auto"])
def test_the_merge_refuses_irreversible_and_other_flags(
    world: World, flag: str, capsys: pytest.CaptureFixture[str]
) -> None:
    world.verdict("PASS")

    with pytest.raises(SystemExit) as refused:
        cli.main(["tracker", "merge", "acme-1", "--pr", "7", flag])

    assert refused.value.code == 2
    assert flag in capsys.readouterr().err
    assert not world.merged()


@pytest.mark.parametrize(
    ("marker", "writer"),
    [
        ("CLAUDECODE", "agent:claude-code"),
        ("CODEX_THREAD_ID", "agent:codex"),
        ("COPILOT_AGENT_SESSION_ID", "agent:copilot"),
    ],
)
def test_the_merge_is_the_same_for_each_agent(
    world: World, monkeypatch: pytest.MonkeyPatch, marker: str, writer: str
) -> None:
    monkeypatch.setenv(marker, "1")
    world.verdict("PASS")

    world.merge()

    (decision,) = world.entries("[merge decision] ")
    assert decision["writer"] == writer
    assert decision["command"] == f"gh pr merge 7 --merge --match-head-commit {HEAD_A}"


def test_the_builder_cannot_give_its_own_verdict(world: World) -> None:
    world.verdict("PASS", reviewer="builder")

    with pytest.raises(ValueError, match="reviewer builder is the builder builder"):
        world.merge()

    assert not world.merged()


def test_a_different_holder_gives_a_verdict_that_merges(world: World) -> None:
    world.verdict("PASS", reviewer="reviewer")

    world.merge()

    assert world.merged()


def test_a_record_without_a_holder_refuses_the_merge(world: World) -> None:
    world.verdict("PASS")
    world.holder = ""

    with pytest.raises(ValueError, match="builder is unknown"):
        world.merge()

    assert not world.merged()


def test_a_reviewer_named_in_a_commit_message_refuses_the_merge(world: World) -> None:
    world.verdict("PASS")
    commit = {"oid": HEAD_A, "messageHeadline": "fix", "messageBody": "Co-authored-by: reviewer"}
    world.pull(HEAD_A, "new", [commit])

    with pytest.raises(ValueError, match="reviewer reviewer is named in commit") as refused:
        world.merge()

    assert "builder" in str(refused.value)
    assert not world.merged()


@pytest.mark.parametrize(
    ("verdict", "runs", "names"),
    [
        ("FAIL", RUNS, "is FAIL"),
        ("PASS", [], "no CI run exists"),
        ("PASS", [{**RUNS[0], "conclusion": "failure"}], "is not green"),
        ("PASS", [{**RUNS[0], "status": "in_progress", "conclusion": ""}], "is not green"),
    ],
)
def test_a_fail_verdict_or_ci_that_is_not_green_refuses_the_merge(
    world: World, verdict: str, runs: list, names: str
) -> None:
    world.verdict(verdict)
    world.pull(HEAD_A, "new", runs=runs)

    with pytest.raises(ValueError, match=names):
        world.merge()

    assert not world.merged()


def test_a_verdict_without_a_holder_name_is_refused(world: World) -> None:
    with pytest.raises(ValueError, match="no holder name is set"):
        world.verdict("PASS", reviewer="")

    assert world.comments == []
