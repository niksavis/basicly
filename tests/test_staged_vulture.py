from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / ".basicly" / "core" / "hooks" / "check_runner.py"
CI_COMMAND = ["vulture", "--min-confidence", "60", "src", ".scripts"]


def _vulture() -> dict[str, Any]:
    checks = tomllib.loads((ROOT / "basicly.toml").read_text(encoding="utf-8"))["verify"]["checks"]
    return next(check for check in checks if check["name"] == "vulture")


def _runner() -> Any:
    spec = importlib.util.spec_from_file_location("staged_vulture_check_runner", RUNNER)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_vulture_runs_in_the_staged_verify_and_in_full_with_the_ci_command() -> None:
    check = _vulture()

    assert set(check["modes"]) == {"staged", "full"}
    assert check["command"] == CI_COMMAND


def test_a_staged_python_change_under_src_or_scripts_runs_vulture() -> None:
    runner = _runner()

    for path in ("src/basicly/removal_log.py", ".scripts/check_module_size.py"):
        assert "vulture" not in runner.scoped_skips(ROOT, "staged", [path]), path


def test_a_staged_change_outside_its_inputs_skips_vulture() -> None:
    runner = _runner()

    assert "vulture" in runner.scoped_skips(ROOT, "staged", ["docs/reference/cli.md"])
    assert "vulture" in runner.scoped_skips(ROOT, "staged", ["tests/test_removal_log.py"])
