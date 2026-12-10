from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from tests.test_harness_trial_runner import _stub_wheel, load_trial_runner

FIXTURES = Path(__file__).resolve().parent / "fixtures"
VALUE = json.loads((FIXTURES / "harness-round3-cases.json").read_text())["cases"]
GOLDEN = {
    case["id"]: case for case in json.loads((FIXTURES / "harness-trials.json").read_text())["cases"]
}
NEW = {"masked-bug", "flaky-test"}
ARM_BOUND = {"catalog-projection", "consumer-upgrade"}


def bind(command: list[str], wheel: Path | None) -> list[str]:
    return [arg.replace("{arm_wheel}", str(wheel)) for arg in command] if wheel else command


def outcomes(
    tmp_path: Path, case: dict[str, Any], overlay: dict[str, str]
) -> tuple[str, list[str]]:
    wheel = None
    if case["id"] in ARM_BOUND:
        if shutil.which("uvx") is None:
            pytest.skip("uvx is not installed")
        tmp_path.joinpath("wheel").mkdir()
        wheel = _stub_wheel(tmp_path / "wheel", 0)
    module = load_trial_runner()
    workspace = tmp_path / "workspace"
    module.write_fixture(workspace, {**case["files"], **overlay})
    visible = module.grade(workspace, bind(case["check"], wheel), 120)["outcome"]
    return visible, [
        module.grade(workspace, bind(command, wheel), 120)["outcome"]
        for command in case["hidden_checks"]
    ]


def test_value_cases_split_setup_and_install_the_arm_wheel() -> None:
    assert {case["id"] for case in VALUE} == set(GOLDEN) | NEW
    for case in VALUE:
        assert "setup" not in case and case["task_setup"] and case["hidden_checks"]
        assert any("{arm_wheel}" in command for command in case["harness_setup"])


@pytest.mark.parametrize(
    "case", [case for case in VALUE if case["id"] in GOLDEN], ids=lambda case: case["id"]
)
def test_value_cases_keep_the_golden_task(case: dict[str, Any]) -> None:
    golden = GOLDEN[case["id"]]
    bound = case["id"] in ARM_BOUND
    for field in (
        ["preserve", "protocol"]
        if bound
        else [
            "prompt",
            "files",
            "check",
            "preserve",
            "protocol",
        ]
    ):
        assert case.get(field) == golden.get(field), field
    if bound:
        assert case["files"] == {
            path: text for path, text in golden["files"].items() if path != "basicly.toml"
        }


@pytest.mark.parametrize(
    "case", [case for case in VALUE if case["id"] in ARM_BOUND], ids=lambda case: case["id"]
)
def test_an_arm_bound_case_runs_only_on_installed_arms_with_the_arm_wheel(
    case: dict[str, Any],
) -> None:
    assert case["modes"] == ["full-basicly"]
    assert "{arm_wheel}" in case["prompt"]
    assert any("{arm_wheel}" in arg for arg in case["check"])
    assert "sys.executable" not in "".join(case["check"])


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


@pytest.mark.parametrize(
    "case", [case for case in VALUE if case["id"] in ARM_BOUND], ids=lambda case: case["id"]
)
def test_an_arm_bound_task_fails_a_hidden_check_untouched(
    tmp_path: Path, case: dict[str, Any]
) -> None:
    assert "failed" in outcomes(tmp_path, case, {})[1]
