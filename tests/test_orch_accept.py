from __future__ import annotations

import importlib
import re
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from tests.test_orch_record import ACTION, T0, FakeTracker, act, decision, repo, writer

__all__ = ["repo"]

accept = importlib.import_module("orch_relay.accept")
log = importlib.import_module("orch_lessons.log")


def _relay(repo: Path) -> str:
    return writer(repo, FakeTracker([])).decide(act("ci-edit"), decision())


def _at(minutes: int):
    return lambda: T0 + timedelta(minutes=minutes)


def test_a_relay_from_orch_decide_is_accepted_for_its_exact_action(repo: Path) -> None:
    shown = accept.check(_relay(repo), "x-0", "app", ACTION, _at(10))

    assert shown.startswith("accepted decision for x-0 in app")
    assert "until 2026-11-19T10:00" in shown


@pytest.mark.parametrize(
    "case",
    [
        ("x-0", "app", ACTION.replace("v1.2.0", "v1.2.1"), 10, "exact action"),
        ("x-0", "other", ACTION, 10, "target repository"),
        ("x-9", "app", ACTION, 10, "record"),
        ("x-0", "app", ACTION, 61, "expired"),
    ],
)
def test_a_relay_that_differs_or_expired_is_refused_by_name(
    repo: Path, case: tuple[str, str, str, int, str]
) -> None:
    record, target, action, minutes, why = case
    with pytest.raises(log.RefusedError, match=why):
        accept.check(_relay(repo), record, target, action, _at(minutes))


def test_a_relay_without_its_entry_stamp_is_refused(repo: Path) -> None:
    text = "\n".join(
        line for line in _relay(repo).splitlines() if not line.startswith("Entry stamp:")
    )

    with pytest.raises(log.RefusedError, match="entry stamp"):
        accept.check(text, "x-0", "app", ACTION, _at(10))


def test_a_text_that_is_no_relay_is_refused() -> None:
    with pytest.raises(log.RefusedError, match="not a relayed decision"):
        accept.check("go ahead", "x-0", "app", ACTION, _at(0))


void = importlib.import_module("orch_relay.void")
pr_head = importlib.import_module("orch_relay.pr_head")
STAMP = "2026-11-19T09:00:00+00:00"


def test_a_voided_relay_is_refused_and_names_the_changed_fact(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    root = tmp_path_factory.mktemp("orchestrator")
    text = _relay(repo)
    seen = accept.Seen(_at(10), lambda stamp: void.reason(root, stamp))
    assert accept.check(text, "x-0", "app", ACTION, seen).startswith("accepted")
    assert void.mark(root, STAMP, "the PR path runs local tests") == (
        f"[void {STAMP}] the PR path runs local tests"
    )
    with pytest.raises(log.RefusedError, match="was voided: the PR path runs local tests"):
        accept.check(text, "x-0", "app", ACTION, seen)
    with pytest.raises(log.RefusedError, match="give the entry stamp of the relay"):
        void.mark(root, "11:33", "why")


def test_a_decision_lists_the_facts_it_rests_on_and_is_still_accepted(repo: Path) -> None:
    facts = ("ntiyc0p is on main at 9117c610", "the lane engine holds 9117c610")
    text = writer(repo, FakeTracker([])).decide(act("ci-edit"), replace(decision(), facts=facts))
    assert "Facts it rests on:\n- ntiyc0p is on main at 9117c610\n- the lane engine" in text
    assert accept.check(text, "x-0", "app", ACTION, _at(10)).startswith("accepted")


WHOLE = "push to PR 89\ngit push origin HEAD:pr/x/abc\ngh pr merge 89 -R o/app --merge"


@pytest.mark.parametrize(
    ("action", "head", "base", "refusal"),
    [
        (f"{WHOLE}\ngit push origin main", "pr/x/abc", "main", None),
        (f"{WHOLE}\ngit push origin main", "pr/x/abc", "", r"refuses the push of main.*--pr-base"),
        (
            "push to PR 89\ngit push origin main\ngh pr merge 89\ngit push origin HEAD:pr/x/abc",
            "pr/x/abc",
            "main",
            "refuses the push of main",
        ),
        (
            "push to PR 89\ngit push origin HEAD:pr/x/abc\ngh pr merge 90\ngit push origin main",
            "pr/x/abc",
            "main",
            "refuses the push of main",
        ),
        (f"{WHOLE}\ngit push origin main other", "pr/x/abc", "main", "refuses the push of other"),
        ("push the fix to PR 89\ngit push origin harness/x", "", "", "without --pr-head"),
        (
            "push to PR #89\ngit push origin HEAD:harness/x",
            "pr/x/abc",
            "",
            "refuses the push of harness/x",
        ),
        (
            "push to pull request 89\ngit push origin HEAD:refs/heads/pr/x/abc",
            "pr/x/abc",
            "",
            None,
        ),
        ("git push origin harness/x", "", "", None),
    ],
)
def test_a_push_to_a_pull_request_must_name_its_head_branch(
    action: str, head: str, base: str, refusal: str | None
) -> None:
    if refusal is None:
        pr_head.check(action, head, base)
        return
    with pytest.raises(log.RefusedError, match=refusal):
        pr_head.check(action, head, base)


def test_orch_decide_refuses_a_pull_request_push_without_its_head(repo: Path) -> None:
    pushed = act("push")
    pushed = type(pushed)("push", "x-0", "app", "push to PR 89\ngit push origin harness/x")
    with pytest.raises(log.RefusedError, match="without --pr-head"):
        writer(repo, FakeTracker([])).decide(pushed, decision())
    text = writer(repo, FakeTracker([])).decide(pushed, decision(pr_head="harness/x"))
    assert "Pull request head: harness/x" in text


def test_orch_decide_takes_the_push_merge_and_base_push_as_one_exact_action(repo: Path) -> None:
    whole = f"{WHOLE}\ngit push origin main"
    pushed = type(act("push"))("push", "x-0", "app", whole)
    why = replace(decision(), pr_head="pr/x/abc", pr_base="main")

    text = writer(repo, FakeTracker([])).decide(pushed, why)

    assert "Pull request base: main" in text
    assert f"Exact action:\n{whole}\n" in text
    assert accept.check(text, "x-0", "app", whole, _at(10)).startswith("accepted")


uses = importlib.import_module("orch_relay.uses")


def test_a_second_accept_of_the_same_relay_is_refused_and_names_the_first_use(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    root = tmp_path_factory.mktemp("orchestrator")
    text = _relay(repo)
    seen = accept.Seen(_at(10), claimed=lambda stamp: uses.claim(root, stamp, _at(10)))

    with pytest.raises(log.RefusedError, match="exact action"):
        accept.check(text, "x-0", "app", ACTION.replace("v1.2.0", "v1.2.1"), seen)
    assert accept.check(text, "x-0", "app", ACTION, seen).startswith("accepted")
    with pytest.raises(
        log.RefusedError,
        match=re.escape(f"the relay of {STAMP} was already accepted at 2026-11-19T09:10:00+00:00"),
    ):
        accept.check(text, "x-0", "app", ACTION, seen)
