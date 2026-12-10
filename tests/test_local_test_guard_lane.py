from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / ".basicly" / "core" / "hooks" / "guard.py"


def _clean_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        capture_output=True,
        check=True,
        env=_clean_env(),
    )


def _guard(command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(GUARD), "claude", "pre"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env=_clean_env(),
        check=False,
    )


@pytest.fixture
def sibling_lane(tmp_path: Path) -> Path:
    main = tmp_path / "main"
    (main / "tests").mkdir(parents=True)
    for name in ("test_a.py", "test_b.py"):
        (main / "tests" / name).write_text("def test_x() -> None:\n    pass\n")
    _git(main, "init", "-q", "-b", "main")
    _git(main, "add", "tests")
    _git(main, "commit", "-q", "-m", "seed")
    _git(main, "worktree", "add", "-q", "-b", "lane", str(tmp_path / "lane"))
    (tmp_path / "lane" / "tests" / "test_a.py").write_text("def test_y() -> None:\n    pass\n")
    return main


@pytest.mark.parametrize(
    "command",
    [
        "cd ../lane && uv run pytest tests/test_a.py -q",
        "cd '../lane' && uv run --no-project --python '>=3.14' --with pytest"
        " python -m pytest -q -p no:cacheprovider 'tests/test_a.py'",
    ],
)
def test_a_test_file_changed_in_a_sibling_lane_is_admitted(
    sibling_lane: Path, command: str
) -> None:
    done = _guard(command, sibling_lane)

    assert done.returncode == 0, done.stderr


def test_a_test_file_unchanged_in_a_sibling_lane_is_refused(sibling_lane: Path) -> None:
    done = _guard("cd ../lane && uv run pytest tests/test_b.py -q", sibling_lane)

    assert done.returncode == 2
    assert "refusing pytest over the unchanged test file tests/test_b.py" in done.stderr


def test_a_bare_pytest_after_a_cd_into_a_sibling_lane_is_refused(sibling_lane: Path) -> None:
    done = _guard("cd ../lane && uv run pytest -q", sibling_lane)

    assert done.returncode == 2
    assert "local-test-guard: refusing" in done.stderr


def test_a_changed_file_after_two_leading_cds_into_a_sibling_lane_is_admitted(
    sibling_lane: Path,
) -> None:
    command = f"cd '{sibling_lane}' && cd '../lane' && uv run pytest tests/test_a.py -q"

    done = _guard(command, sibling_lane)

    assert done.returncode == 0, done.stderr


def test_an_unchanged_file_after_two_leading_cds_into_a_sibling_lane_is_refused(
    sibling_lane: Path,
) -> None:
    command = f"cd '{sibling_lane}' && cd '../lane' && uv run pytest tests/test_b.py -q"

    done = _guard(command, sibling_lane)

    assert done.returncode == 2
    assert "refusing pytest over the unchanged test file tests/test_b.py" in done.stderr
