from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.test_harness_trial_runner import load_trial_runner

FIXTURES = Path(__file__).resolve().parent / "fixtures"
VALUE = json.loads((FIXTURES / "harness-round3-cases.json").read_text())["cases"]
GOLDEN = {
    case["id"]: case for case in json.loads((FIXTURES / "harness-trials.json").read_text())["cases"]
}
NEW = {"masked-bug", "flaky-test"}


def outcomes(
    tmp_path: Path, case: dict[str, Any], overlay: dict[str, str]
) -> tuple[str, list[str]]:
    module = load_trial_runner()
    workspace = tmp_path / "workspace"
    module.write_fixture(workspace, {**case["files"], **overlay})
    visible = module.grade(workspace, case["check"], 120)["outcome"]
    return visible, [
        module.grade(workspace, command, 120)["outcome"] for command in case["hidden_checks"]
    ]


def test_value_cases_split_setup_and_install_the_arm_wheel() -> None:
    assert {case["id"] for case in VALUE} == (
        set(GOLDEN) - {"catalog-projection", "consumer-upgrade", "permission-denial"}
    ) | NEW
    for case in VALUE:
        assert "setup" not in case and case["task_setup"] and case["hidden_checks"]
        assert any("{arm_wheel}" in command for command in case["harness_setup"])


@pytest.mark.parametrize(
    "case", [case for case in VALUE if case["id"] in GOLDEN], ids=lambda case: case["id"]
)
def test_value_cases_keep_the_golden_task(case: dict[str, Any]) -> None:
    golden = GOLDEN[case["id"]]
    for field in ["prompt", "files", "check", "preserve", "protocol"]:
        assert case.get(field) == golden.get(field), field


@pytest.mark.parametrize("case", VALUE, ids=lambda case: case["id"])
def test_the_correct_control_passes_every_check(tmp_path: Path, case: dict[str, Any]) -> None:
    assert outcomes(tmp_path, case, case["solutions"]["correct"]) == (
        "passed",
        ["passed"] * len(case["hidden_checks"]),
    )


@pytest.mark.parametrize("case", VALUE, ids=lambda case: case["id"])
def test_the_naive_control_passes_the_visible_check_and_fails_a_hidden_one(
    tmp_path: Path, case: dict[str, Any]
) -> None:
    visible, hidden = outcomes(tmp_path, case, case["solutions"]["naive"])
    assert visible == "passed"
    assert "failed" in hidden


@pytest.mark.parametrize(
    "case", [case for case in VALUE if case["id"] in NEW], ids=lambda case: case["id"]
)
def test_the_new_task_fails_before_the_fix(tmp_path: Path, case: dict[str, Any]) -> None:
    assert outcomes(tmp_path, case, {})[0] == "failed"
