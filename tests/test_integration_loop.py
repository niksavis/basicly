from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from basicly import (
    decisions,
    loop,
    loop_state,
    merge,
    needs_input,
    owned_store,
    policy,
    run_record,
    runner,
    tracker,
    worktree,
)
from basicly.config import VERIFY_GATE_PROVIDER
from basicly.decompose import ChildSpec
from tests import flipped_tracker, standin_agent

_GATED = {
    "depends_on": (),
    "demonstration": "run `basicly loop status` and read the lane phase",
}

SENTINEL = "BROKEN"
_PROBE = f"import pathlib,sys; sys.exit(1 if pathlib.Path({SENTINEL!r}).exists() else 0)"

_BASE_CONFIG = f"""\
[worktree]
base_branch = "main"
concurrency = 4

[[verify.checks]]
name = "sentinel"
command = [{Path(sys.executable).name!r}, "-c", {_PROBE!r}]
modes = ["fast", "full"]

[policy]
required_gates = ["verify"]
max_rework = 2

[policy.sizing]
# The fixture's files are tiny; without this floor the sizing governor refuses
# every plan as under-scoped before a child is ever created.
working_set_min = 1
"""

_MANUAL_RUNNER_CONFIG = """
[runner]
default = "manual"
"""

_STANDIN_RUNNER_CONFIG = f"""
[runner]
default = "standin"

[[runner.agents]]
name = "standin"
command = [
  {Path(sys.executable).as_posix()!r},
  {(Path(__file__).parent / "standin_agent.py").as_posix()!r},
  "-p",
  "{{prompt}}",
]
usage_format = "claude-stream-json"
"""


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return proc.stdout


_ROOT = "fx-1"


def _seed_tracker(repo: Path) -> None:

    flipped_tracker.flipped_repo(repo)
    flipped_tracker.seed(repo, _ROOT, title="the fixture root", issue_type="epic")


def _tracker(cwd: Path, *args: str) -> None:

    tracker.write(cwd, list(args))


def _commit(cwd: Path, path: str, body: str, message: str) -> None:
    (cwd / path).write_text(body, encoding="utf-8")
    _git(cwd, "add", "--", path)
    _git(cwd, "commit", "-m", message)


def _create_bead(repo: Path, title: str, *, issue_type: str = "task", parent: str = _ROOT) -> str:

    record = tracker.create_record(
        repo,
        [
            "create",
            title,
            "-t",
            issue_type,
            "-d",
            f"## Trigger\n\nWhen the fixture dispatches {title}, I want it to land, "
            f"so I can assert the lane closed.\n",
            "--acceptance",
            f"- Given the fixture when {title} then it lands",
            "--requirements",
            "- The fixture repository only",
            "--parent",
            parent,
            "--json",
        ],
    )

    _review(repo, record)
    return record


def _review(repo: Path, record: str) -> None:
    tracker.write(
        repo,
        [
            "comments",
            "add",
            record,
            "Agree to run the configured sentinel check for each criterion",
        ],
    )
    shown = tracker.kit(repo, "record_view").read_record(tracker.ledger_dir(repo), record)
    process = tracker.kit(repo, "process_evidence")
    criteria = process.criteria(shown["fields"])
    payload = {
        "invest": dict.fromkeys(process.INVEST, "The fixture has one isolated measurable scope"),
        "conversation": [shown["comment_log"][-1]["seq"]],
        "checks": [
            {
                "criterion": criterion,
                "command": [Path(sys.executable).name, "-c", _PROBE],
                "expected": "Sentinel check exits successfully",
            }
            for criterion in criteria
        ],
    }
    tracker.write(repo, ["review", record, "--evidence", json.dumps(payload)])


def _show(repo: Path, issue_id: str) -> dict:
    return tracker.read_record(repo, issue_id) or {}


def _status(repo: Path, issue_id: str) -> str:
    return str(_show(repo, issue_id)["status"])


def _subtasks_by_title(repo: Path, parent: str) -> dict[str, str]:

    return {
        str(dep["title"]): str(dep["id"])
        for dep in _show(repo, parent).get("dependents") or []
        if dep.get("dependency_type") == "parent-child"
    }


def _seed_repo(tmp_path: Path, runner_config: str) -> Path:
    repo = tmp_path / "consumer"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Harness Test")
    _git(repo, "config", "basicly.holder", "Harness Test")
    _git(repo, "config", "user.email", "harness@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "basicly.toml").write_text(_BASE_CONFIG + runner_config, encoding="utf-8")
    (repo / "app.txt").write_text("start\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: seed the fixture repo")

    _seed_tracker(repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: initialize the beads workspace")
    return repo


@pytest.fixture
def harness_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(worktree, "install_worktree_hooks", lambda _wt: "hooks: stubbed")
    return _seed_repo(tmp_path, _MANUAL_RUNNER_CONFIG)


def _to_build(repo: Path, issue_id: str, *, execution: str = "session") -> loop.AdvanceResult:
    intake = loop.advance(repo, issue_id, inputs=loop.Inputs(work_type="task"))
    assert intake.action == "classified", intake.detail
    assert intake.to_phase == "classify"
    assert intake.checkpoint is None
    assert policy.checkpoint_approved(repo, issue_id, "classify")
    assert policy.active_grant(repo, issue_id) is None
    _review(repo, issue_id)
    return loop.advance(repo, issue_id, inputs=loop.Inputs(execution=execution))


def test_ship_refuses_a_leaf_whose_branch_never_merged(harness_repo: Path) -> None:
    repo = harness_repo
    issue = _create_bead(repo, "strand the work")

    _to_build(repo, issue)
    state = loop_state.read_node_state(repo, issue)
    assert state.worktree is not None
    session = worktree.load_session(state.worktree.name, repo)
    assert session is not None
    _commit(
        Path(session.worktree_path), "app.txt", "stranded\n", f"feat: strand the work ({issue})"
    )

    _tracker(
        repo,
        "gate",
        "report",
        issue,
        "--gate",
        "verify",
        "--provider",
        VERIFY_GATE_PROVIDER,
        "--status",
        "pass",
    )
    assert loop_state.read_node_state(repo, issue).phase == "verify"
    authorized = loop.advance(repo, issue)
    assert authorized.action == "shipped", authorized.detail
    assert loop_state.read_node_state(repo, issue).phase == "ship"

    refused = loop.advance(repo, issue)
    assert refused.blocked
    assert "not merged" in refused.detail
    assert _status(repo, issue) != "closed"
    assert Path(session.worktree_path).is_dir()


def test_a_sub_task_is_not_closed_by_a_sibling_whose_id_extends_it(
    harness_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    repo = harness_repo
    lane = _create_bead(repo, "collide the sub-task ids")

    _to_build(repo, lane)
    state = loop_state.read_node_state(repo, lane)
    assert state.worktree is not None
    session = worktree.load_session(state.worktree.name, repo)
    assert session is not None
    tree = Path(session.worktree_path)

    plan = tuple(
        ChildSpec(f"step {n}", (f"Given step {n} when run then done",), ("app.txt",), **_GATED)
        for n in range(1, 11)
    )
    numbers = iter(range(1, 11))
    ids = owned_store.kit(repo).events.ids
    monkeypatch.setattr(ids, "next_child_id", lambda parent, _minted: f"{parent}.{next(numbers)}")
    loop.advance(repo, lane, inputs=loop.Inputs(children=plan))
    by_title = _subtasks_by_title(repo, lane)
    assert len(by_title) == 10
    first, tenth = by_title["step 1"], by_title["step 10"]
    assert tenth.startswith(first), f"the fixture needs nested ids, got {first} and {tenth}"

    loop.advance(repo, lane)
    _commit(tree, "ten.txt", "done\n", f"feat: the tenth step ({tenth})")

    still_waiting = loop.advance(repo, lane)
    assert still_waiting.blocked, still_waiting.detail
    assert first in still_waiting.detail
    assert _status(repo, first) != "closed"


def test_the_engine_commits_the_claim_before_provisioning(harness_repo: Path) -> None:
    repo = harness_repo
    issue = _create_bead(repo, "publish the claim")
    assert _git(repo, "status", "--porcelain").strip() != ""

    _to_build(repo, issue)
    assert _git(repo, "log", "-1", "--format=%s").strip() == (
        f"chore(tracker): record the claim before provisioning ({issue})"
    )
    tracked = _git(repo, "show", "--name-only", "--format=", "HEAD").split()
    assert tracked and all(path.startswith(".basicly/ledger/") for path in tracked)


def test_a_non_tracker_dirty_base_is_left_alone(harness_repo: Path) -> None:
    repo = harness_repo
    issue = _create_bead(repo, "guard the base")
    (repo / "app.txt").write_text("someone else was here\n", encoding="utf-8")

    assert merge.commit_tracker_state(repo, issue) is False
    assert "app.txt" in _git(repo, "status", "--porcelain")


@pytest.fixture
def standin_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:

    monkeypatch.setattr(worktree, "install_worktree_hooks", lambda _wt: "hooks: stubbed")
    runner.reset_process_budget()
    return _seed_repo(tmp_path, _STANDIN_RUNNER_CONFIG)


def _set_modes(monkeypatch: pytest.MonkeyPatch, **modes: str) -> None:
    monkeypatch.setenv(standin_agent.MODES_ENV, json.dumps(modes))


def _dispatches(repo: Path, issue_id: str) -> list[dict]:
    return run_record.dispatch_history(repo).get(issue_id, [])


def _merge_commits(repo: Path) -> list[str]:

    subjects = _git(repo, "log", "--format=%s", "--first-parent", "main").splitlines()
    return [subject for subject in subjects if subject.startswith("chore(worktree):")]


def test_a_dispatched_agent_that_exits_non_zero_blocks_and_lands_nothing(
    standin_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    repo = standin_repo
    _set_modes(monkeypatch, default=standin_agent.FAIL)
    issue = _create_bead(repo, "watch the agent fall over")

    blocked = _to_build(repo, issue, execution="worker")
    assert blocked.blocked
    assert f"exit {standin_agent.FAIL_CODE}" in blocked.detail, blocked.detail
    assert standin_agent.FAIL_MESSAGE in blocked.detail, blocked.detail

    state = loop_state.read_node_state(repo, issue)
    assert state.worktree is not None
    session = worktree.load_session(state.worktree.name, repo)
    assert session is not None
    tree = Path(session.worktree_path)
    assert _git(tree, "log", "--format=%s", f"main..{session.branch}").strip() == ""
    assert _merge_commits(repo) == []
    assert _status(repo, issue) != "closed"
    assert policy.rework_attempts(repo, issue, merge.MERGE_GATE) == 0

    records = _dispatches(repo, issue)
    assert [record["outcome"] for record in records] == [run_record.FAILED]
    assert records[0]["returncode"] == standin_agent.FAIL_CODE


def test_a_dispatched_agent_that_cannot_resolve_a_fact_surfaces_it(
    standin_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    repo = standin_repo
    _set_modes(monkeypatch, default=standin_agent.NEEDS_INPUT)
    issue = _create_bead(repo, "make the agent block")

    blocked = _to_build(repo, issue, execution="worker")
    assert blocked.needs_input == standin_agent.NEEDS_FACT, blocked.detail
    assert standin_agent.NEEDS_DETAIL in blocked.detail

    queued = [item for item in decisions.pending(repo, issue) if item.kind == "needs-input"]
    assert [item.question for item in queued] == [standin_agent.NEEDS_FACT]
    state = loop_state.read_node_state(repo, issue)
    assert state.worktree is not None
    session = worktree.load_session(state.worktree.name, repo)
    assert session is not None
    tree = Path(session.worktree_path)
    assert not (tree / needs_input.SENTINEL_FILE).exists()
    assert _git(tree, "log", "--format=%s", f"main..{session.branch}").strip() == ""
    assert _merge_commits(repo) == []
