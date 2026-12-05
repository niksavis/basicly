from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
TARGETS = ("AGENTS.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md")


def _section(target: str, heading: str) -> str:
    text = (ROOT / target).read_text(encoding="utf-8")
    return re.split(
        r"\n#{2,3} ",
        re.split(rf"(?m)^#{{2,3}} {re.escape(heading)}\n", text, maxsplit=1)[1],
        maxsplit=1,
    )[0]


NEVER_GATE = (
    "Never skip, weaken or bypass a test, lint, type check or hook to make it pass "
    "(`--no-verify`, `core.hooksPath`, deleting the check). Fix the cause. "
    "If you think a gate is wrong, say so and stop."
)
DECIDE = (
    "Decide small, reversible things yourself. "
    "Ask when a missing fact would change the result, and name the fact."
)


@pytest.mark.parametrize("target", TARGETS)
def test_an_approved_ci_edit_reuses_approval_after_a_phase_or_agent_change(target: str) -> None:
    rule = _section(target, "Ask first")
    assert "An approval covers the named action and scope once." in rule
    assert "Tool access is not approval." in rule


@pytest.mark.parametrize("target", TARGETS)
def test_a_different_unapproved_ci_edit_still_requires_explicit_approval(target: str) -> None:
    rule = _section(target, "Ask first")
    assert "Get explicit approval from the person before you:" in rule
    assert "An approval covers the named action and scope once." in rule
    assert (
        "- edit CI/CD, deployment, ignore or secrets files, agent settings, "
        "or hook configuration;" in rule
    )


@pytest.mark.parametrize("target", TARGETS)
def test_safe_read_only_clarification_precedes_a_missing_fact_question(target: str) -> None:
    assert f"- {DECIDE}" in _section(target, "Work")


@pytest.mark.parametrize("target", TARGETS)
def test_a_frozen_release_finishes_started_work_and_reports_broader_blockers(target: str) -> None:
    assert f"- {DECIDE}" in _section(target, "Work")


@pytest.mark.parametrize("target", TARGETS)
def test_a_nonblocking_adjacent_bug_is_recorded_without_implementation(target: str) -> None:
    work = _section(target, "Work")
    assert f"- {DECIDE}" in work
    assert "- Track work in the tracker. One record, one branch, one pull request" in work


@pytest.mark.parametrize("target", TARGETS)
def test_prior_approval_changes_neither_confirmation_categories_nor_gate_protections(
    target: str,
) -> None:
    rule = _section(target, "Ask first")
    categories = tuple(line for line in rule.splitlines() if line.startswith("- "))
    assert categories == (
        "- force-push, rewrite history, or discard uncommitted work (`git reset --hard`, "
        "`git checkout -- <path>`, `git restore`, `git stash`, `git clean`, `rm -rf`);",
        "- read or write a `.env*` file;",
        "- delete files, branches or data outside your task;",
        "- edit CI/CD, deployment, ignore or secrets files, agent settings, or hook configuration;",
        "- add, remove or upgrade a dependency;",
        "- make a network call outside your task;",
        "- merge to the main branch, tag, release, or make a repository public.",
    )
    assert "Tool access is not approval." in rule
    assert f"- {NEVER_GATE}" in _section(target, "Never")
