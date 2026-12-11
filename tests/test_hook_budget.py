from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import sysconfig
import time
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".basicly" / "core" / "hooks"
LOCAL = ("fast", "staged")
TEST_RUN = re.compile(
    r"(^|\s)(pytest|py\.test|vitest|jest)(\s|$)|\b(npm|pnpm|yarn) (run )?test\b|(^|\s)pyright(\s|$)"
)
LEDGER_PATHS = (".basicly/ledger", "basicly.d/x.toml", "pyproject.toml")
SECONDS = 10.0


def _timed_argv(name: str) -> list[str]:
    if name == "lint-imports":
        binary = shutil.which("lint-imports", path=sysconfig.get_path("scripts"))
        assert binary is not None
        return [binary, "--no-cache"]
    return [sys.executable, str(ROOT / ".scripts" / "check_docs_citations.py")]


def _check_runner() -> Any:
    spec = importlib.util.spec_from_file_location("budget_check_runner", HOOKS / "check_runner.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _checks() -> list[dict[str, Any]]:
    found = []
    for path in [ROOT / "basicly.toml", *sorted((ROOT / "basicly.d").glob("*.toml"))]:
        found += tomllib.loads(path.read_text(encoding="utf-8")).get("verify", {}).get("checks", [])
    return found


def _command(check: dict[str, Any]) -> str:
    command = check["command"]
    return " ".join(command) if isinstance(command, list) else str(command)


def test_no_local_check_runs_a_test_suite_or_a_whole_repo_type_check() -> None:
    offenders = [
        check["name"]
        for check in _checks()
        if set(check.get("modes") or []) & set(LOCAL) and TEST_RUN.search(_command(check))
    ]

    assert offenders == [], f"move these checks to mode full, CI runs them: {offenders}"


def test_the_kit_pre_commit_and_pre_push_specs_run_no_test_suite() -> None:
    hooks = (HOOKS / "hooks.yaml").read_text(encoding="utf-8")
    scripts = re.findall(r"script: ([\w.-]+)\n\s+stage: (?:pre-commit|pre-push)", hooks)

    found = [
        name for name in scripts if TEST_RUN.search((HOOKS / name).read_text(encoding="utf-8"))
    ]

    assert scripts and found == []


@pytest.mark.parametrize(
    "name",
    [
        "declared-dependencies",
        "ledger-fsck",
        "marker-families",
        "ledger-bodies",
    ],
)
def test_a_ledger_only_check_runs_on_a_ledger_waiver_or_config_commit_only(name: str) -> None:
    runner = _check_runner()

    for path in LEDGER_PATHS:
        assert name not in runner.scoped_skips(ROOT, "fast", [path]), path
    assert name in runner.scoped_skips(ROOT, "fast", ["src/basicly/tuning.py"])
    assert name in runner.scoped_skips(ROOT, "fast", ["tests/test_hook_budget.py"])


def test_a_one_file_change_selects_only_seconds_long_local_checks() -> None:
    runner = _check_runner()
    local = {check["name"] for check in _checks() if "fast" in (check.get("modes") or [])}

    chosen = local - set(runner.scoped_skips(ROOT, "fast", ["src/basicly/tuning.py"]))

    assert chosen <= {
        "ruff",
        "ruff-format",
        "kit-deployment",
        "test-naming",
        "spend-accuracy",
        "no-comments",
        "docs-claims",
        "waivers",
        "release-notes",
        "corpus-drift",
        "lint-imports",
        "docs-citations",
    }
    for name in ("lint-imports", "docs-citations"):
        started = time.monotonic()
        done = subprocess.run(_timed_argv(name), cwd=ROOT, capture_output=True, check=False)
        took = time.monotonic() - started
        assert done.returncode == 0, (name, done.stdout[-400:])
        assert took < SECONDS, f"{name} took {took:.1f} s, over the {SECONDS:.0f} s budget"


def test_the_push_checks_are_a_closed_seconds_long_set_that_runs_no_tests() -> None:
    pushed = {check["name"]: check for check in _checks() if check.get("push") is True}

    assert set(pushed) == {"noqa-debt", "module-size", "docs-index-push"}
    for name, check in pushed.items():
        command = check["command"]
        assert TEST_RUN.search(_command(check)) is None, name
        started = time.monotonic()
        done = subprocess.run(
            [sys.executable, str(ROOT / command[-1])], cwd=ROOT, capture_output=True, check=False
        )
        took = time.monotonic() - started
        assert done.returncode == 0, (name, done.stdout[-400:])
        assert took < SECONDS, f"{name} took {took:.1f} s, over the {SECONDS:.0f} s budget"


def test_the_live_ledger_tests_run_in_full_only_and_ledger_fsck_stays_in_fast() -> None:
    fast = {check["name"] for check in _checks() if "fast" in (check.get("modes") or [])}
    live = next(check for check in _checks() if check["name"] == "pytest-live-ledger")
    fsck = next(check for check in _checks() if check["name"] == "ledger-fsck")

    assert live.get("modes") == ["full"]
    assert "pytest-live-ledger" not in fast
    assert "ledger-fsck" in fast
    assert ".basicly/ledger" in (fsck.get("inputs") or [])


def test_waivers_runs_in_full_only_and_no_longer_in_the_local_hooks() -> None:
    waivers = next(check for check in _checks() if check["name"] == "waivers")

    assert waivers.get("modes") == ["full"]


def _fix_command(check: dict[str, Any]) -> list[str]:
    return [str(part) for part in check.get("fix_command") or []]


def _folder_args(check: dict[str, Any], root: Path) -> list[str]:
    return [
        f"{check['name']}: {part}" for part in _fix_command(check)[1:] if (root / part).is_dir()
    ]


def test_a_fix_command_that_names_a_folder_is_found(tmp_path: Path) -> None:
    (tmp_path / "mods").mkdir()
    check = {"name": "fmt", "fix_command": ["prettier", "--write", "mods", "eslint.config.mjs"]}

    assert _folder_args(check, tmp_path) == ["fmt: mods"]


def _hook_commands() -> list[tuple[str, str]]:
    found = []
    for path in (ROOT / "lefthook.yml", ROOT / ".basicly" / "lefthook.yml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for stage in ("pre-commit", "pre-push"):
            for name, spec in ((data.get(stage) or {}).get("commands") or {}).items():
                found.append((f"{path.name} {stage} {name}", str((spec or {}).get("run") or "")))
    return found


@pytest.mark.parametrize(
    "command", ["uv run pytest -q", "npm test", "npm run test", "pnpm test", "vitest run", "jest"]
)
def test_the_test_runner_pattern_sees_each_runner(command: str) -> None:
    assert TEST_RUN.search(command)


def test_no_fix_command_runs_a_test_runner_or_names_a_folder() -> None:
    runners = [
        check["name"] for check in _checks() if TEST_RUN.search(" ".join(_fix_command(check)))
    ]
    folders = [found for check in _checks() for found in _folder_args(check, ROOT)]

    assert runners == [], f"a fix command runs a test runner: {runners}"
    assert folders == [], f"a fix command names a folder instead of the staged files: {folders}"


def test_no_pre_commit_or_pre_push_command_runs_a_test_runner() -> None:
    commands = _hook_commands()
    found = [name for name, run in commands if TEST_RUN.search(run)]

    assert commands and found == []
