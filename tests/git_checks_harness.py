from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import yaml

ROOT = Path(__file__).resolve().parents[1]
HOOKS = Path(".basicly/core/hooks")
CONFIG = Path(".basicly/lefthook.yml")
FROZEN_CONFIG = ROOT / "tests/fixtures/git_checks/lefthook.yml"
DROPPED = frozenset({
    "BASICLY_CHECKOUT",
    "BASICLY_FOREIGN_HOOK",
    "BASICLY_HOOK_ARGS",
    "BASICLY_HOOK_RESULT",
    "BASICLY_HOOK_SPECS",
    "BASICLY_RUNNING_HOOKS",
    "BASICLY_PUSH_REFS",
    "BASICLY_SECRET_EXCLUDE",
    "BASICLY_SNAPSHOT_LINKS",
    "BASICLY_SNAPSHOT_TREE",
    "CI",
    "CLAUDE_CODE_SESSION_ID",
    "ORCH_SESSION_ID",
    "VIRTUAL_ENV",
})


def clean_env(**extra: str) -> dict[str, str]:
    kept = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key not in DROPPED
    }
    return {**kept, **extra}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.strip()


def repository(tmp_path: Path, *, config: bool = False) -> Path:
    repo = tmp_path / "repo"
    for part in ("hooks", "kit"):
        shutil.copytree(
            ROOT / ".basicly/core" / part,
            repo / ".basicly/core" / part,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    if config:
        shutil.copyfile(FROZEN_CONFIG, repo / CONFIG)
    git(tmp_path, "init", "-q", "-b", "main", str(repo))
    git(repo, "config", "user.name", "Test User")
    git(repo, "config", "user.email", "test.user@example.com")
    commit_all(repo, "chore: seed")
    return repo


def commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def stage_file(repo: Path, name: str, text: str) -> None:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", name)


def stage_specs(stage: str) -> list[dict]:
    data = yaml.safe_load(FROZEN_CONFIG.read_text(encoding="utf-8"))
    return json.loads(data[stage]["commands"]["basicly-dispatch"]["env"]["BASICLY_HOOK_SPECS"])


def spec(name: str, stage: str = "pre-commit", **fields: object) -> dict:
    return {
        "id": name,
        "script": f"checks/{name}.py",
        "stage": stage,
        "pass_filenames": False,
        "always_run": True,
        "files": "",
        "manager": "git",
        **fields,
    }


def dispatch(
    repo: Path, specs: list[dict], *, args: tuple[str, ...] = (), refs: str = ""
) -> subprocess.CompletedProcess[str]:
    env = clean_env(BASICLY_HOOK_SPECS=json.dumps(specs), BASICLY_HOOK_ARGS=json.dumps(args))
    if refs:
        env["BASICLY_PUSH_REFS"] = refs
    return subprocess.run(
        [sys.executable, str(repo / HOOKS / "lefthook-runtime.py"), "dispatch"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def git_checks(
    repo: Path,
    argv: str | tuple[str, ...],
    specs: list[dict] | None = None,
    *,
    refs: str = "",
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    extra = {"BASICLY_HOOK_SPECS": json.dumps(specs)} if specs is not None else {}
    words = (argv,) if isinstance(argv, str) else argv
    return subprocess.run(
        [sys.executable, str(repo / HOOKS / "git_checks.py"), *words],
        cwd=repo,
        env=clean_env(**extra, **(env or {})),
        input=refs,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def hook_module(name: str) -> ModuleType:
    found = importlib.util.spec_from_file_location(
        f"git_checks_test_{name}", ROOT / HOOKS / f"{name}.py"
    )
    assert found is not None
    assert found.loader is not None
    module = importlib.util.module_from_spec(found)
    sys.modules[found.name] = module
    found.loader.exec_module(module)
    return module
