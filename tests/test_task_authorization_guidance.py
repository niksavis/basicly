from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
NEVER_GATE = (
    "- Never skip, weaken or bypass a test, lint, type check or hook to make it pass "
    "(`--no-verify`, `core.hooksPath`, deleting the check). Fix the cause. "
    "If you think a gate is wrong, say so and stop."
)
DECIDE = (
    "- Decide small, reversible things yourself. "
    "Ask when a missing fact would change the result, and name the fact."
)
LOCAL_SCOPE = "- Locally, run only the tests of the files you changed. CI runs the full suite."


def _section(text: str, heading: str) -> str:
    return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.parametrize("path", ["AGENTS.md"])
def test_baselines_authorize_the_task_and_preserve_real_protections(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    assert NEVER_GATE in _section(text, "Never")
    assert "Get explicit approval from the person before you:" in _section(text, "Ask first")
    assert DECIDE in _section(text, "Work")


@pytest.mark.parametrize("root", [".agents/skills", ".claude/skills"])
def test_loop_skill_does_not_reintroduce_grant_ceremonies(root: str) -> None:
    text = (ROOT / root / "harness-loop/SKILL.md").read_text(encoding="utf-8")
    assert "[operations](references/operations.md)" in text
    text += "\n" + (ROOT / root / "harness-loop/references/operations.md").read_text(
        encoding="utf-8"
    )
    assert "task request authorizes classification, decomposition and completion" in text
    assert "Do not create a synthetic grant" in text
    assert "basicly policy grant" not in text
    assert "Get an explicit yes before you relay a confirm code" not in text
    assert "basicly loop kill <id>" in text
    assert "--confirm <code>" in text
    assert "equivalent trusted inputs" in text


@pytest.mark.parametrize("root", [".agents/skills", ".claude/skills"])
def test_plan_guidance_keeps_spending_limits_optional(root: str) -> None:
    text = (ROOT / root / "decompose-plan/SKILL.md").read_text(encoding="utf-8")
    assert "Spending limits and historical integrity fields are optional" in text
    assert "Omit it when the user sets no limit" in text
    assert "`budget_tokens` | absent" not in text
    assert "`integrity` | absent" not in text
    assert "`demonstration` | absent" in text


@pytest.mark.parametrize("root", [".agents/skills", ".claude/skills"])
def test_release_guidance_requires_gates_without_a_permission_ladder(root: str) -> None:
    text = (ROOT / root / "release-process/SKILL.md").read_text(encoding="utf-8")
    assert "may cut, tag and publish a release without a person's approval" in text
    assert "every required workflow is green on the exact commit it tags" in text
    assert "never reruns a workflow until it passes" in text
    assert "never deletes, moves or retags an existing tag" in text
    assert "user release request" not in text
    assert "green L3 grant" not in text


def test_optional_budget_command_is_documented_without_grants() -> None:
    text = (ROOT / ".basicly/core/skills/harness-loop/references/many-lanes.md").read_text(
        encoding="utf-8"
    )
    assert "basicly policy budget <epic> --tokens N" in text
    assert "basicly policy budget <epic> --clear" in text
    assert "basicly policy grant" not in text


@pytest.mark.parametrize("path", ["AGENTS.md"])
def test_baselines_keep_one_owner_and_make_orchestration_explicit(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    work = _section(text, "Work")
    assert (
        "- When you deliver work, track it in the tracker: one record, one branch, one pull" in work
    )
    assert "Use `basicly loop` for non-trivial work" not in text


@pytest.mark.parametrize("path", ["AGENTS.md"])
def test_observer_repair_does_not_depend_on_a_working_controller(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    assert "If you think a gate is wrong, say so and stop." in _section(text, "Never")
    assert "When you report, say what ran, what failed and what did not run." in _section(
        text, "Done"
    )
    assert LOCAL_SCOPE in _section(text, "Work")


@pytest.mark.parametrize("path", ["AGENTS.md"])
def test_only_a_task_that_asks_for_delivery_needs_the_delivery_steps(path: str) -> None:
    done = _section((ROOT / path).read_text(encoding="utf-8"), "Done")
    assert (
        "When the task asks you to deliver, commit, push or open a pull request, done means" in done
    )
    assert "When the task asks only for a change, done means the change is made and checked" in done
    assert "do not file a record, branch, commit or open a pull request unasked" in done
