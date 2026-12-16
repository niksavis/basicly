from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from basicly import consumer_proof

CORE = Path(__file__).resolve().parents[1] / ".basicly" / "core"
VAULT = "https://example.invalid/team/vault"
SCAN = f"'{sys.executable}' .basicly/core/hooks/tracker-path-scan.py"
MARKER = {
    "archive": "ledger-archive",
    "files": {},
    "notice": "The vault holds this history.",
    "prefix": "app",
    "schema": "basicly.tracker.retired-ledger.v1",
    "vault_digest": hashlib.sha256(VAULT.encode()).hexdigest(),
}
REFRESH = "git diff --cached --quiet -- kit.txt || cp kit.txt bundled.txt"
SAME = '[["cmp", "kit.txt", "bundled.txt"]]'


CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True, env=CLEAN
    ).stdout


def _repository(path: Path, files: dict[str, str]) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.name", "Proof Holder")
    _git(path, "config", "user.email", "holder@example.invalid")
    for name, text in files.items():
        (path / name).parent.mkdir(exist_ok=True)
        (path / name).write_text(text, encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "chore: start")
    return path


def _throwaway_proof(
    tmp_path: Path, hook: str | None, ci: str, tracker: dict[str, str] | None = None
) -> dict[str, object]:
    _repository(tmp_path / "app", {"kit.txt": "old\n", "bundled.txt": "old\n", **(tracker or {})})
    tool = _repository(
        tmp_path / "tool",
        {"basicly.toml": f'[[release.consumers]]\nname = "app"\nci = {ci}\n'},
    )

    def run(argv: list[str], cwd: Path, env: dict[str, str]) -> int:
        if argv[:2] == ["uv", "build"]:
            out = Path(argv[argv.index("-o") + 1])
            out.mkdir(parents=True)
            (out / "tool-1.0.0-py3-none-any.whl").write_bytes(b"wheel")
            return 0
        if argv[0] == "uvx":
            (cwd / "kit.txt").write_text("new\n", encoding="utf-8")
            for part in ("hooks", "kit/tracker"):
                shutil.copytree(CORE / part, cwd / ".basicly" / "core" / part)
            if hook is not None:
                target = cwd / ".git" / "hooks" / "pre-commit"
                target.parent.mkdir(exist_ok=True)
                target.write_text(f"#!/bin/sh\n{hook}\n", encoding="utf-8")
                target.chmod(0o755)
            return 0
        return consumer_proof.execute(argv, cwd, env)

    def no_records(_clone: Path, _env: dict[str, str], _wheel: str) -> list[dict[str, object]]:
        raise AssertionError("a throwaway proof reads no tracker record")

    result = consumer_proof.run_proof(
        tool, {}, run, no_records, consumer_proof.Scope(tmp_path / "work", throwaway=True)
    )
    return consumer_proof.consumer_results(result)[0]


def _steps(item: dict[str, object]) -> list[str]:
    steps = item["steps"]
    assert isinstance(steps, list)
    return [step["step"] for step in steps]


def test_a_throwaway_proof_runs_the_hook_that_refreshes_a_bundled_copy(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, REFRESH, SAME)

    assert item["passed"] is True
    assert _steps(item) == ["install", "stage", "pre-commit", "ci"]


@pytest.mark.parametrize("hook", [None, "exit 0"], ids=["no-hook", "hook-without-refresh"])
def test_a_ci_failure_that_remains_after_the_hook_fails_the_proof(
    tmp_path: Path, hook: str | None
) -> None:
    item = _throwaway_proof(tmp_path, hook, SAME)

    assert item["passed"] is False
    assert consumer_proof.failure(item) == "step ci exited 1"


def test_a_failing_consumer_hook_fails_the_proof_before_its_ci(tmp_path: Path) -> None:
    item = _throwaway_proof(tmp_path, "exit 3", '[["true"]]')

    assert item["passed"] is False
    assert consumer_proof.failure(item).startswith("step pre-commit exited")
    assert _steps(item) == ["install", "stage", "pre-commit"]


def test_a_vault_consumer_runs_its_tracker_hook_against_a_throwaway_vault(tmp_path: Path) -> None:
    tracker = {
        consumer_proof.VAULT_CONFIG: f'vault = "{VAULT}"\nprefix = "app"\n',
        ".basicly/ledger": json.dumps(MARKER),
    }

    item = _throwaway_proof(tmp_path, SCAN, '[["true"]]', tracker)

    clone = tmp_path / "work" / "app"
    log = Path(str(item["log"])).read_text(encoding="utf-8")
    assert item["passed"] is True, log
    assert _steps(item) == ["install", "vault", "vault", "stage", "pre-commit", "restore", "ci"]
    assert {name: (clone / name).read_text(encoding="utf-8") for name in tracker} == tracker
    assert _git(clone, "diff", "--cached", "--name-only", "--", *tracker) == ""
    assert "example.invalid" not in log


def test_a_tracker_hook_that_reaches_for_the_real_vault_fails_the_proof(tmp_path: Path) -> None:
    tracker = {consumer_proof.VAULT_CONFIG: f'vault = "{VAULT}"\nprefix = "app"\n'}
    hook = f"git show HEAD:{consumer_proof.VAULT_CONFIG} > {consumer_proof.VAULT_CONFIG}\n{SCAN}"

    item = _throwaway_proof(tmp_path, hook, '[["true"]]', tracker)

    assert item["passed"] is False
    assert consumer_proof.failure(item).startswith("step pre-commit exited")
