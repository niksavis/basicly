from __future__ import annotations

from pathlib import Path

import pytest

VERIFICATION = (
    Path(__file__).parent.parent / ".agents/skills/harness-loop/references/verification.md"
).read_text(encoding="utf-8")
LOCAL_SCOPE = "- Locally, run only the tests of the files you changed. CI runs the full suite."
NEVER_GATE = (
    "- Never skip, weaken or bypass a test, lint, type check or hook to make it pass "
    "(`--no-verify`, `core.hooksPath`, deleting the check). Fix the cause. "
    "If you think a gate is wrong, say so and stop."
)


@pytest.fixture(params=["AGENTS.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md"])
def baseline(request: pytest.FixtureRequest) -> str:
    return (Path(__file__).parent.parent / request.param).read_text(encoding="utf-8")


def test_commands_limit_local_verification_to_staged_changes(baseline: str) -> None:
    commands = baseline.split("Commands:\n", 1)[1]
    assert "whole suite then one file" not in commands
    assert commands.index("uv run pytest tests/test_cli.py -q") < commands.index(
        "uv run basicly verify --mode staged --affected"
    )
    assert "uv run basicly verify --mode full" not in commands
    assert LOCAL_SCOPE in baseline


@pytest.mark.parametrize(
    "required",
    [
        pytest.param(("focused checks while editing", "cheap gates first"), id="small-code-edit"),
        pytest.param(
            (
                "tracker-only or phase-only",
                "rerun affected checks",
                "existing engine",
                "equivalent trusted inputs",
            ),
            id="tracker-only-update",
        ),
        pytest.param(
            ("source or environment inputs change", "rerun affected checks"), id="changed-inputs"
        ),
        pytest.param(("check fails", "fix its cause", "rerun"), id="failed-check"),
        pytest.param(("Before a local commit", "staged changes"), id="local-commit"),
        pytest.param(
            ("release candidate", "passing full verification from CI"), id="release-candidate"
        ),
    ],
)
def test_the_verification_reference_states_the_required_action_for_each_scenario(
    required: tuple[str, ...],
) -> None:
    assert any(all(term in line for term in required) for line in VERIFICATION.splitlines())


def test_the_quality_gate_points_each_scenario_at_the_verification_reference(
    baseline: str,
) -> None:
    assert LOCAL_SCOPE in baseline
    checks = baseline.split("## Checks that run\n", 1)[1].split("\n## ", 1)[0]
    assert "a broad local test run" in checks


def test_verification_guidance_preserves_mandatory_gates(baseline: str) -> None:
    assert NEVER_GATE in baseline
    assert (
        "a commit or phase transition alone does not invalidate equivalent evidence"
        in VERIFICATION.lower()
    )
