from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from basicly import lefthook_binary, lefthook_config
from basicly.catalog import bundled_catalog_root

GIT_CHECKS = (
    "git_checks.py",
    "git_checks_launch.py",
    "git_checks_lefthook.py",
    "git_checks_run.py",
    "git_checks_selftest.py",
    "git_checks_specs.py",
    "run-python.sh",
)


def repository(path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid")):
        subprocess.run(["git", "config", key, value], cwd=path, check=True)
    destination = path / ".basicly/core/hooks"
    destination.mkdir(parents=True)
    for name in ("lefthook-runtime.py", "staged-snapshot.py", *GIT_CHECKS):
        shutil.copyfile(bundled_catalog_root() / "hooks" / name, destination / name)
    lefthook_binary.sync_binary(path)
    return path


def git_hook(repo: Path, stage: str, stdin: str = "") -> subprocess.CompletedProcess:
    launcher = repo / ".git" / f"basicly-test-{stage}"
    launcher.write_bytes(
        lefthook_config.render_git_launcher(stage, Path(".basicly/core/hooks"), b"")
    )
    return subprocess.run(
        ["sh", str(launcher)],
        cwd=repo,
        input=stdin,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )


def invoke(
    repo: Path, manager: str, stage: str, payload: dict | None = None
) -> subprocess.CompletedProcess:
    if manager == "git":
        return git_hook(repo, stage, json.dumps(payload or {}))
    return subprocess.run(
        [sys.executable, str(repo / ".basicly/core/hooks/lefthook-runtime.py"), manager, stage],
        cwd=repo,
        input=json.dumps(payload or {}),
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
