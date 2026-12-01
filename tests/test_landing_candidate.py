from __future__ import annotations

import functools
from pathlib import Path

import pytest

from basicly import (
    ci_landing,
    delivery_pr,
    landing_candidate,
    landing_guard,
    merge,
    orch_note,
    verify,
    worktree,
)
from tests.delivery_pr_fixture import CLOCK, RECORD, Gh, _commit, _git, _repo

LANE = "lane-a"


@pytest.fixture(autouse=True)
def _no_provisioning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worktree, "_provision_worktree", lambda _s, _r: [])


def _behind(tmp_path: Path, lane_text: str, base_path: str, base_text: str) -> worktree.Session:
    repo = _repo(tmp_path)
    _git(repo, "branch", "-u", "origin/main", "main")
    start = _git(repo, "rev-parse", "main")
    lane_path = worktree.worktrees_root(repo) / LANE
    _git(repo, "worktree", "add", "-q", "-b", f"harness/{LANE}", str(lane_path), start)
    _commit(lane_path, "src/lane.py", lane_text)
    _commit(repo, base_path, base_text)
    _git(repo, "push", "-q", "origin", "main")
    session = worktree.Session(LANE, f"harness/{LANE}", "main", start, str(lane_path), "now")
    worktree.save_session(session, repo)
    return session


def _root(session: worktree.Session) -> Path:
    return worktree.main_checkout(session.path)


def _left(root: Path) -> tuple[bool, str]:
    name = landing_candidate.name_of(LANE)
    branch = _git(root, "branch", "--list", f"harness/{name}")
    return (worktree.worktrees_root(root) / name).exists(), branch


def test_a_lane_behind_main_lands_from_a_replay_without_moving_the_lane(tmp_path: Path) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/base.py", "BASE = 1\n")
    root = _root(session)
    lane_head = _git(root, "rev-parse", session.branch)
    decided = landing_candidate.diff_digest(root, f"origin/main...{lane_head}")

    built = landing_candidate.build(root, session, tmp_path / "engine", RECORD)

    assert built.ok and built.session is not None
    tip = _git(root, "rev-parse", built.session.branch)
    assert built.session.name == LANE
    assert _git(root, "rev-parse", session.branch) == lane_head
    assert landing_candidate.diff_digest(root, "origin/main", tip) == decided
    candidate = ci_landing.Candidate(LANE, RECORD, _git(root, "rev-parse", "main"), tip)
    landed = delivery_pr.deliver(root, candidate, "main", Gh(root), CLOCK)
    assert _git(root, "rev-parse", f"{landed.commit}^2") == tip
    assert landing_candidate.finish(root, built.session, tmp_path / "engine", landed=True) == ""
    assert _left(root) == (False, "")
    assert _git(root, "rev-parse", session.branch) == lane_head


def test_a_lane_that_holds_main_needs_no_replay(tmp_path: Path) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/base.py", "BASE = 1\n")
    root = _root(session)
    _git(session.path, "rebase", "-q", "origin/main")

    built = landing_candidate.build(root, session, tmp_path / "engine", RECORD)

    assert built.ok and built.session is None
    assert _left(root) == (False, "")


def test_a_conflicting_replay_is_refused_and_leaves_the_lane_as_it_was(tmp_path: Path) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/lane.py", "LANE = 2\n")
    root = _root(session)
    lane_head = _git(root, "rev-parse", session.branch)

    built = landing_candidate.build(root, session, tmp_path / "engine", RECORD)

    assert built.status == landing_candidate.CONFLICT
    assert built.conflicts == ("src/lane.py",)
    assert "the lane is unchanged" in built.detail
    assert _git(root, "rev-parse", session.branch) == lane_head
    assert _left(root) == (False, "")


def test_a_clean_replay_whose_diff_changes_is_refused(tmp_path: Path) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/base.py", "BASE = 1\n")
    root = _root(session)
    _commit(session.path, "src/app.py", "VALUE = 1\n\n\n\n\n\n\n\nLANE_EDIT = 1\n")
    _commit(root, "src/app.py", "BASE_EDIT = 1\nVALUE = 1\n")
    _git(root, "push", "-q", "origin", "main")
    lane_head = _git(root, "rev-parse", session.branch)

    built = landing_candidate.build(root, session, tmp_path / "engine", RECORD)

    assert built.status == landing_candidate.DIFFERS
    assert "changes its diff" in built.detail
    assert _git(root, "rev-parse", session.branch) == lane_head
    assert _left(root) == (False, "")


def test_a_lane_that_changes_the_engine_lands_from_the_candidate_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/base.py", "BASE = 1\n")
    root = _root(session)
    clock = merge._Landing(root, RECORD)
    subject = object()
    monkeypatch.setattr(landing_guard, "capture", lambda *_a, **_k: subject)
    refused = merge.MergeResult(LANE, "not-ready", "Landing changes the executing engine")
    monkeypatch.setattr(merge, "_engine_preflight", lambda *_a: refused)
    monkeypatch.setattr(merge, "_deliver_pr", lambda *_a: pytest.fail("pushed from a stale engine"))

    result = merge._candidate_route(session, "ci", clock)

    assert result is not None and result.status == "not-ready"
    candidate = worktree.worktrees_root(root) / landing_candidate.name_of(LANE)
    assert f"uv run --project {candidate} --directory {root}" in result.detail
    assert f"worktree merge {LANE} --bead {RECORD} --delivery pr --close" in result.detail
    assert _left(root)[0]
    rerun = landing_candidate.build(root, session, candidate / "src" / "basicly", RECORD)
    assert rerun.ok and rerun.session is not None and rerun.session.path == candidate
    note = landing_candidate.finish(root, rerun.session, candidate / "src" / "basicly", landed=True)
    assert f"basicly worktree cleanup {landing_candidate.name_of(LANE)}" in note
    assert _left(root)[0]


def _route(monkeypatch: pytest.MonkeyPatch, gh: Gh) -> None:
    monkeypatch.setattr(orch_note, "note", lambda *_a, **_k: None)
    monkeypatch.setattr(ci_landing, "local_checks", lambda _w: verify.VerifyReport("full", ()))
    monkeypatch.setattr(delivery_pr, "deliver", functools.partial(delivery_pr.deliver, gh=gh))


def test_the_merge_route_lands_a_behind_lane_without_not_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/base.py", "BASE = 1\n")
    root = _root(session)
    lane_head = _git(root, "rev-parse", session.branch)
    _route(monkeypatch, Gh(root))

    result = merge._candidate_route(session, "ci", merge._Landing(root, RECORD))

    assert result is not None and result.merged, result
    assert _git(root, "rev-parse", f"{result.landed_head}^2") != lane_head
    assert _git(root, "rev-parse", session.branch) == lane_head
    assert _left(root) == (False, "")


def test_a_failed_proof_keeps_the_candidate_so_an_unchanged_rerun_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/base.py", "BASE = 1\n")
    root = _root(session)
    _route(monkeypatch, Gh(root, "failure"))
    clock = merge._Landing(root, RECORD)

    first = merge._candidate_route(session, "ci", clock)
    tip = _git(root, "rev-parse", f"harness/{landing_candidate.name_of(LANE)}")
    second = merge._candidate_route(session, "ci", clock)

    assert first is not None and first.status == "verify-failed"
    assert "stays, so a rerun proves the same head" in first.detail
    assert second is not None and second.status == "verify-failed"
    assert "already ended failure" in second.detail
    assert "nothing is pushed" in second.detail
    assert _git(root, "rev-parse", f"harness/{landing_candidate.name_of(LANE)}") == tip


def test_a_candidate_older_than_main_is_rebuilt_from_the_base_and_refused_from_itself(
    tmp_path: Path,
) -> None:
    session = _behind(tmp_path, "LANE = 1\n", "src/base.py", "BASE = 1\n")
    root = _root(session)
    first = landing_candidate.build(root, session, tmp_path / "engine", RECORD)
    assert first.session is not None
    old = _git(root, "rev-parse", first.session.branch)
    _commit(root, "src/later.py", "LATER = 1\n")
    _git(root, "push", "-q", "origin", "main")
    inside = first.session.path / "src" / "basicly"

    refused = landing_candidate.build(root, session, inside, RECORD)
    rebuilt = landing_candidate.build(root, session, tmp_path / "engine", RECORD)

    assert refused.status == landing_candidate.DIFFERS
    assert "run the merge from the base checkout to rebuild it" in refused.detail
    assert rebuilt.ok and rebuilt.session is not None
    tip = _git(root, "rev-parse", rebuilt.session.branch)
    assert tip != old
    assert _git(root, "merge-base", "--is-ancestor", "origin/main", tip) == ""
