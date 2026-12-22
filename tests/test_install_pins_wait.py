from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / ".scripts" / "wait_for_install_pins.sh"
WORKFLOW = REPO / ".github" / "workflows" / "install-pins.yml"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the stand-in tools are POSIX")


def _wait(tmp_path: Path, *, passes_at: int, git: str = "exit 0") -> subprocess.CompletedProcess:
    calls = tmp_path / "calls"
    check = (
        f'echo x >> "{calls}"; count=$(wc -l < "{calls}"); echo "check run $((count))"; '
        f"echo detail; test $((count)) -ge {passes_at}"
    )
    for name, body in {"uv": check, "git": git, "sleep": "exit 0"}.items():
        tool = tmp_path / name
        tool.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        tool.chmod(0o755)
    env = {
        **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "PINS_ATTEMPTS": "4",
    }
    return subprocess.run(
        ["sh", str(SCRIPT)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_two_red_checks_and_then_a_green_one_end_green(tmp_path: Path) -> None:
    done = _wait(tmp_path, passes_at=3)

    assert done.returncode == 0
    assert done.stdout.startswith("waiting for the pull request that moves the install pins")
    assert "check run 3\ndetail" in done.stdout
    assert "check run 4" not in done.stdout


def test_pins_that_never_move_end_red_with_the_full_last_check(tmp_path: Path) -> None:
    done = _wait(tmp_path, passes_at=99)

    assert done.returncode == 1
    assert done.stdout.endswith("check run 4\ndetail\n")


def test_a_failed_pull_is_named_and_the_wait_goes_on(tmp_path: Path) -> None:
    done = _wait(tmp_path, passes_at=2, git="echo offline >&2; exit 1")

    assert done.returncode == 0
    assert done.stdout.count(": git pull failed") == 2
    assert "offline" in done.stderr


def test_only_the_run_after_a_release_waits() -> None:
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["install-pins"]["steps"]
    ran = {step["run"]: step["if"] for step in steps if "run" in step}

    assert ran == {
        "uv run python .scripts/check_install_pins.py": "github.event_name != 'workflow_run'",
        "sh .scripts/wait_for_install_pins.sh": "github.event_name == 'workflow_run'",
    }
