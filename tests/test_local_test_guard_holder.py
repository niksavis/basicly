from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / ".basicly" / "core" / "hooks" / "guard.py"
PLANNED = "uv run pytest tests/test_b.py -q"
STUB = """import json
print(json.dumps({"records": [{"fields": {"assignee": "dev-h0ld", "process_review": {
    "checks": [{"command": ["uv", "run", "pytest", "tests/test_b.py", "-q"]}]}}}]}))
"""


def _clean_env(**extra: str) -> dict[str, str]:
    kept = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key != "BASICLY_HOLDER"
    }
    return {**kept, **extra}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        capture_output=True,
        check=True,
        env=_clean_env(),
    )


def _guard(command: str, cwd: Path, **extra: str) -> subprocess.CompletedProcess[str]:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(GUARD), "claude", "pre"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env=_clean_env(**extra),
        check=False,
    )


@pytest.fixture
def planned_repo(tmp_path: Path) -> Path:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_b.py").write_text("def test_x() -> None:\n    pass\n")
    cli = tmp_path / ".basicly" / "core" / "kit" / "tracker" / "cli.py"
    cli.parent.mkdir(parents=True)
    cli.write_text(STUB)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "seed")
    return tmp_path


def test_a_planned_file_is_admitted_when_basicly_holder_names_its_holder(
    planned_repo: Path,
) -> None:
    done = _guard(PLANNED, planned_repo, BASICLY_HOLDER="dev-h0ld")

    assert done.returncode == 0, done.stderr


def test_basicly_holder_wins_over_the_git_config_holder(planned_repo: Path) -> None:
    _git(planned_repo, "config", "basicly.holder", "dev-0ther")

    done = _guard(PLANNED, planned_repo, BASICLY_HOLDER="dev-h0ld")

    assert done.returncode == 0, done.stderr


def test_a_planned_file_is_admitted_when_git_config_names_its_holder(planned_repo: Path) -> None:
    _git(planned_repo, "config", "basicly.holder", "dev-h0ld")

    done = _guard(PLANNED, planned_repo)

    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("holder", [{}, {"BASICLY_HOLDER": "dev-0ther"}])
def test_an_unchanged_file_with_no_record_of_the_holder_is_refused(
    planned_repo: Path, holder: dict[str, str]
) -> None:
    done = _guard(PLANNED, planned_repo, **holder)

    assert done.returncode == 2
    assert "refusing pytest over the unchanged test file tests/test_b.py" in done.stderr


def test_a_broad_run_is_refused_even_for_the_holder(planned_repo: Path) -> None:
    done = _guard("uv run pytest -q", planned_repo, BASICLY_HOLDER="dev-h0ld")

    assert done.returncode == 2
    assert "local-test-guard: refusing" in done.stderr


def test_a_planned_file_beside_a_changed_one_is_admitted(planned_repo: Path) -> None:
    (planned_repo / "tests" / "test_new.py").write_text("def test_y() -> None:\n    pass\n")

    done = _guard(
        "uv run pytest tests/test_new.py tests/test_b.py -q",
        planned_repo,
        BASICLY_HOLDER="dev-h0ld",
    )

    assert done.returncode == 0, done.stderr


def test_the_test_file_of_a_changed_module_is_admitted(planned_repo: Path) -> None:
    (planned_repo / "tests" / "test_board.py").write_text("def test_z() -> None:\n    pass\n")
    _git(planned_repo, "add", ".")
    _git(planned_repo, "commit", "-q", "-m", "board test")
    (planned_repo / "src").mkdir()
    (planned_repo / "src" / "board.py").write_text("VALUE = 1\n")

    done = _guard("uv run pytest tests/test_board.py -q", planned_repo)

    assert done.returncode == 0, done.stderr
