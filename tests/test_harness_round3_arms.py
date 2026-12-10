from __future__ import annotations

import importlib
import tempfile
from pathlib import Path

import pytest

from basicly import runner
from tests.test_eval_harness_trials import load_driver
from tests.test_harness_trial_runner import load_trial_runner

MODEL = "claude-fixture"


def wheels(tmp_path: Path) -> tuple[Path, Path]:
    old, new = tmp_path / "basicly-0.65.0-py3-none-any.whl", tmp_path / "basicly-new.whl"
    old.write_bytes(b"old wheel")
    new.write_bytes(b"new wheel")
    return old, new


def test_the_round3_arms_load_as_one_value_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = load_driver(monkeypatch)
    arms = importlib.import_module("harness_round3_arms")
    old, new = wheels(tmp_path)

    flags = arms.write_arms(old, new, tmp_path / "arms")
    loaded = driver.load_arms(flags, "claude")
    controls = {flag.partition("=")[0]: driver.arm_controls(flag) for flag in flags}

    assert [name for name, *_ in loaded] == ["P", "O", "N", "N-bash"]
    assert {name: mode for name, _, _, mode in loaded} == {
        "P": "plain",
        "O": "full-basicly",
        "N": "full-basicly",
        "N-bash": "full-basicly",
    }
    assert controls["O"]["wheel"] == str(old.resolve())
    assert controls["N"]["wheel"] == controls["N-bash"]["wheel"] == str(new.resolve())
    assert "wheel" not in controls["P"]
    assert [controls[name]["skill_tool"] for name in ["P", "O", "N", "N-bash"]] == [
        True,
        True,
        True,
        False,
    ]
    assert all(
        controls[name]["environment"] == {"CLAUDE_CODE_SESSION_ID": None} for name in controls
    )


def test_the_round3_arms_refuse_a_missing_wheel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    load_driver(monkeypatch)
    arms = importlib.import_module("harness_round3_arms")
    old, _ = wheels(tmp_path)

    with pytest.raises(ValueError, match="arm N needs an existing wheel file"):
        arms.write_arms(old, tmp_path / "missing.whl", tmp_path / "arms")


@pytest.mark.parametrize("mode", ["plain", "gates-only", "full-basicly"])
def test_every_claude_value_arm_reads_only_project_and_local_settings(mode: str) -> None:
    load_trial_runner()
    claude = importlib.import_module("harness_trial_claude")
    spec = runner.RunnerSpec("claude", command=("claude", "-p", "{prompt}"), model=MODEL)

    command = claude.configure(spec, mode).command

    assert command[command.index("--setting-sources") + 1] == "project,local"


def test_a_trial_output_under_the_claude_temp_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = load_driver(monkeypatch)
    temp = tmp_path / "temp"
    (temp / "claude-1000").mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(temp))

    with pytest.raises(ValueError, match="under the Claude Code temp folder"):
        driver.validate_trial_location(temp / "claude-1000" / "s" / "round3", {})
    with pytest.raises(ValueError, match="under the Claude Code temp folder"):
        driver.validate_trial_location(temp / "claude-2000" / "round3", {})


def test_a_trial_output_under_the_configured_claude_temp_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = load_driver(monkeypatch)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temp"))
    configured = tmp_path / "claude-scratch"
    configured.mkdir()

    with pytest.raises(ValueError, match="under the Claude Code temp folder"):
        driver.validate_trial_location(
            configured / "round3", {"CLAUDE_CODE_TMPDIR": str(configured)}
        )


def test_a_trial_output_beside_the_claude_temp_folder_is_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = load_driver(monkeypatch)
    temp = tmp_path / "temp"
    (temp / "claude-1000").mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(temp))

    driver.validate_trial_location(temp / "trials" / "round3", {})
    driver.validate_trial_location(tmp_path / "home" / "round3", {})
