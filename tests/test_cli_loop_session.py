from __future__ import annotations

import json

import pytest

from basicly import cli, loop_session, policy
from basicly.decisions import DecisionItem

_GRANT = policy.Grant(level="L2", token_budget=5000, spent_at_issue=800)


@pytest.fixture(autouse=True)
def _no_ambient_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy, "active_grant", lambda *_a, **_k: None)
    monkeypatch.setattr(policy, "active_token_limit", lambda *_a, **_k: None)


def _grant(monkeypatch: pytest.MonkeyPatch, grant: policy.Grant | None = _GRANT) -> None:
    monkeypatch.setattr(policy, "active_grant", lambda *_a, **_k: grant)
    limit = None if grant is None else policy.TokenLimit(5000, spent_at_issue=800)
    monkeypatch.setattr(policy, "active_token_limit", lambda *_a, **_k: limit)


def _observation(**overrides: object) -> loop_session.Observation:
    defaults: dict[str, object] = {
        "root_issue": "basicly-epic",
        "root_status": "open",
        "children_total": 3,
        "children_open": 2,
        "done": False,
        "lanes": (
            loop_session.LaneView(
                issue_id="basicly-epic.1",
                status="in_progress",
                worktree="basicly-epic-1",
                branch="harness/basicly-epic-1",
                live=True,
                last_agent="claude",
                last_outcome="executed",
                last_run_at="2026-07-25T10:00:00+00:00",
                last_tokens=1200,
            ),
        ),
        "pending_decisions": (
            DecisionItem(
                decision_id="basicly-epic.1#abc123",
                issue_id="basicly-epic.1",
                kind="validate",
                question="ship without the migration?",
            ),
        ),
        "token_budget": 5000,
        "spent_tokens": 1200,
        "human_wait_s": 5_400,
        "delegated_wait_s": 45,
        "dispatch_s": 92.5,
    }
    defaults.update(overrides)
    return loop_session.Observation(**defaults)  # type: ignore[arg-type]


def test_loop_session_prints_the_attach_surface(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _grant(monkeypatch)
    monkeypatch.setattr(loop_session, "observe", lambda *_a, **_k: _observation())

    assert cli.main(["loop", "session", "basicly-epic"]) == 0
    out = capsys.readouterr().out
    assert "root:       basicly-epic (open)" in out
    assert "children:   3 total, 2 open" in out
    assert "basicly-epic.1 (in_progress) -> basicly-epic-1 on harness/basicly-epic-1 [live]" in out
    assert "last run: claude executed at 2026-07-25T10:00:00+00:00, 1200 tokens" in out
    assert "decisions:  1 pending" in out
    assert "ship without the migration?" in out
    assert (
        "budget:     400/5000 tokens under the explicit limit (set at 800 measured tokens)" in out
    )


def test_loop_session_never_offers_lifetime_spend_against_the_budget(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    _grant(monkeypatch)
    monkeypatch.setattr(loop_session, "observe", lambda *_a, **_k: _observation())

    assert cli.main(["loop", "session", "basicly-epic"]) == 0
    out = capsys.readouterr().out
    assert "1200/5000" not in out
    assert (
        "budget:     400/5000 tokens under the explicit limit (set at 800 measured tokens)" in out
    )
    assert "lifetime:   1200 tokens over this session's track" in out


def test_loop_session_json_names_the_window_each_spend_figure_covers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    _grant(monkeypatch)
    monkeypatch.setattr(loop_session, "observe", lambda *_a, **_k: _observation())

    assert cli.main(["loop", "session", "basicly-epic", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert (payload["grant_spent_tokens"], payload["grant_baseline_tokens"]) == (400, 800)
    assert set(payload["spend_windows"]) == {"spent_tokens", "grant_spent_tokens", "token_budget"}
    assert "all time" in payload["spend_windows"]["spent_tokens"]
    assert "limit_spent_tokens" in payload["spend_windows"]["token_budget"]
    assert (payload["limit_spent_tokens"], payload["limit_baseline_tokens"]) == (400, 800)


def test_loop_session_json_reports_no_grant_window_when_there_is_no_grant(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(loop_session, "observe", lambda *_a, **_k: _observation())

    assert cli.main(["loop", "session", "basicly-epic", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert (payload["grant_spent_tokens"], payload["grant_baseline_tokens"]) == (None, None)
    assert (payload["limit_spent_tokens"], payload["limit_baseline_tokens"]) == (None, None)


def test_loop_session_reports_human_wait_apart_from_dispatch(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    monkeypatch.setattr(loop_session, "observe", lambda *_a, **_k: _observation())

    assert cli.main(["loop", "session", "basicly-epic"]) == 0
    assert "wait:       1.5h human, 45s delegated (dispatch 2m)" in capsys.readouterr().out


def test_loop_session_observes_the_labelled_cut_it_was_given(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    seen: list[str | None] = []
    monkeypatch.setattr(
        loop_session,
        "observe",
        lambda *_a, lane_label=None, **_k: (
            seen.append(lane_label) or _observation(lane_label=lane_label)
        ),
    )

    assert cli.main(["loop", "session", "basicly-epic", "--label", "release-v0.7.0"]) == 0
    assert seen == ["release-v0.7.0"]
    assert "select:     label 'release-v0.7.0'" in capsys.readouterr().out


def test_loop_session_names_a_root_without_lanes_decisions_or_limit(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        loop_session,
        "observe",
        lambda *_a, **_k: _observation(
            lanes=(),
            pending_decisions=(),
            token_budget=None,
            spent_tokens=0,
        ),
    )

    assert cli.main(["loop", "session", "basicly-epic"]) == 0
    out = capsys.readouterr().out
    assert "supervisor" not in out
    assert "lane:       (no in-flight lanes)" in out
    assert "decisions:  none pending" in out
    assert "budget:     no explicit limit; 0 measured tokens over this task" in out


def test_loop_session_json_emits_the_whole_observation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(loop_session, "observe", lambda *_a, **_k: _observation())

    assert cli.main(["loop", "session", "basicly-epic", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["root_issue"] == "basicly-epic"
    assert "holder" not in payload
    assert payload["lanes"][0]["branch"] == "harness/basicly-epic-1"
    assert payload["lanes"][0]["last_tokens"] == 1200
    assert payload["pending_decisions"][0]["kind"] == "validate"
    assert (payload["token_budget"], payload["spent_tokens"]) == (5000, 1200)
    assert (payload["human_wait_s"], payload["delegated_wait_s"], payload["dispatch_s"]) == (
        5_400,
        45,
        92.5,
    )
    assert "supervised" not in payload
