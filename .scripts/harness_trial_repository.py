from __future__ import annotations

import io
import os
import shutil
import subprocess  # nosec B404 # Fixed git argv over evaluator-named public repositories.
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from basicly import runner

MIRRORS = "TRIAL_REPOSITORY_MIRRORS"
CACHE = "TRIAL_REPOSITORY_CACHE"
FORMS = frozenset({"plain", "installed"})
FOOTPRINT = (
    "AGENTS.md",
    "AGENTS.override.md",
    "CLAUDE.md",
    ".basicly",
    ".agents",
    ".claude",
    ".codex",
    "basicly.toml",
    "basicly.d",
    "basicly.local.toml",
    "lefthook.yml",
    ".basicly-tracker.toml",
)
IDENTITY = (("user.name", "Trial Author"), ("user.email", "author@example.test"))


def _git(*args: str, data: bytes | None = None) -> bytes:
    done = subprocess.run(  # nosec B603 B607 # Fixed git argv without shell parsing.
        ["git", *args],
        input=data,
        env=runner.sanitised_git_env(os.environ),
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        detail = done.stderr.decode(errors="replace").strip()[-300:]
        raise ValueError(f"git {args[2] if args[0] == '-C' else args[0]} failed: {detail}")
    return done.stdout


def _relative(name: str) -> bool:
    path = PurePosixPath(name)
    return bool(name) and not path.is_absolute() and ".." not in path.parts and "\\" not in name


def spec(case: dict[str, Any]) -> dict[str, str]:
    source = case.get("repository")
    if not isinstance(source, dict) or not all(
        isinstance(source.get(key), str) and source[key] for key in ("url", "base", "fix")
    ):
        raise ValueError("a repository case names its url, base and fix")
    if not source["url"].startswith("https://"):
        raise ValueError("a repository case names a public https url")
    hidden = case.get("hidden_files")
    if (
        not isinstance(hidden, list)
        or not hidden
        or not all(isinstance(name, str) and _relative(name) for name in hidden)
    ):
        raise ValueError("a repository case names its hidden files as relative paths")
    return source


def _has(repository: Path, commit: str) -> bool:
    try:
        _git("-C", str(repository), "cat-file", "-e", f"{commit}^{{commit}}")
    except ValueError:
        return False
    return True


def source(case: dict[str, Any]) -> Path:
    repository = spec(case)
    name = PurePosixPath(repository["url"].rstrip("/")).name.removesuffix(".git")
    wanted = (repository["base"], repository["fix"])
    if mirrors := os.environ.get(MIRRORS):
        for candidate in (Path(mirrors) / f"{name}.git", Path(mirrors) / name):
            if candidate.exists() and all(_has(candidate, commit) for commit in wanted):
                return candidate
    root = os.environ.get(CACHE) or str(Path(tempfile.gettempdir()) / "basicly-trial-repositories")
    cache = Path(root) / f"{name}.git"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        _git("clone", "--mirror", "--quiet", repository["url"], str(cache))
    if not all(_has(cache, commit) for commit in wanted):
        _git("-C", str(cache), "fetch", "--quiet", "origin")
    if not all(_has(cache, commit) for commit in wanted):
        raise ValueError(f"{name} holds no base or fix commit of the case")
    return cache


def strip(workspace: Path) -> None:
    for name in FOOTPRINT:
        path = workspace / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()


def materialize(case: dict[str, Any], workspace: Path, form: str) -> None:
    if form not in FORMS:
        raise ValueError(f"unknown repository form: {form}")
    repository = spec(case)
    archive = _git("-C", str(source(case)), "archive", "--format=tar", repository["base"])
    workspace.mkdir(parents=True, exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(workspace, filter="data")
    if form == "plain":
        strip(workspace)
    _git("init", "-q", str(workspace))
    for key, value in IDENTITY:
        _git("-C", str(workspace), "config", key, value)
    _git("-C", str(workspace), "add", "-A")
    _git("-C", str(workspace), "commit", "-qm", "chore: start the task")


def install_hidden(case: dict[str, Any], workspace: Path) -> None:
    repository = spec(case)
    origin = source(case)
    for name in case["hidden_files"]:
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_git("-C", str(origin), "show", f"{repository['fix']}:{name}"))


def apply_fix(case: dict[str, Any], workspace: Path, form: str) -> None:
    repository = spec(case)
    skipped = [*case["hidden_files"], *(FOOTPRINT if form == "plain" else ())]
    patch = _git(
        "-C",
        str(source(case)),
        "diff",
        "--binary",
        repository["base"],
        repository["fix"],
        "--",
        ".",
        *[f":(exclude){name}" for name in skipped],
    )
    if patch:
        _git("-C", str(workspace), "apply", "--whitespace=nowarn", "-", data=patch)
