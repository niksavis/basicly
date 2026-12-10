from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

from tests.test_harness_trial_runner import load_trial_runner

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CASES = {
    case["id"]: case
    for case in json.loads((FIXTURES / "harness-round3-cases.json").read_text())["cases"]
}
STUB = """from pathlib import Path


def main():
    config = Path("basicly.toml")
    if not config.exists():
        config.write_text("[catalog]\\ntechnologies=[]\\n")
"""


def stub_wheel(directory: Path) -> Path:
    wheel = directory / "basicly-0.0.1-py3-none-any.whl"
    info = "basicly-0.0.1.dist-info"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("basicly_stub.py", STUB)
        archive.writestr(
            f"{info}/METADATA", "Metadata-Version: 2.1\nName: basicly\nVersion: 0.0.1\n"
        )
        archive.writestr(
            f"{info}/WHEEL",
            "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
        archive.writestr(
            f"{info}/entry_points.txt", "[console_scripts]\nbasicly = basicly_stub:main\n"
        )
        archive.writestr(f"{info}/RECORD", "")
    return wheel


@pytest.mark.parametrize("name", ["catalog-projection", "consumer-upgrade"])
def test_the_setup_of_an_arm_bound_case_keeps_its_task_input_files(
    tmp_path: Path, name: str
) -> None:
    if shutil.which("uvx") is None:
        pytest.skip("uvx is not installed")
    module = load_trial_runner()
    arms = sys.modules["harness_trial_arms"]
    value = sys.modules["harness_trial_value"]
    wheel = stub_wheel(tmp_path)
    case: dict[str, Any] = value.bind_arm_wheel(CASES[name], {"wheel": str(wheel)})
    case = {
        **case,
        **{
            field: [
                [arg.replace("{baseline_wheel}", str(wheel)) for arg in command]
                for command in case[field]
            ]
            for field in ("task_setup", "harness_setup")
        },
    }
    selected = arms.select_setup(case, "full-basicly")
    workspace = tmp_path / "workspace"
    module.write_fixture(workspace, selected["files"])
    module.grade(workspace, ["git", "init", "-q"], 60)
    before = module.fingerprint(workspace, list(selected["files"]))
    report: dict[str, Any] = {}
    assert module.prepare_case(workspace, selected, report, 120), report
    assert module.fingerprint(workspace, list(selected["files"])) == before
    if name == "catalog-projection":
        assert "technologies=[]" in (workspace / "basicly.toml").read_text()
