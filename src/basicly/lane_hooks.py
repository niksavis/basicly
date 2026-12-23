from __future__ import annotations

from pathlib import Path

from . import __version__, scaffolds, state
from .checkout import main_checkout
from .config import load_project_paths
from .hooks import hook_installation_writes, missing_hook_installations
from .schema import ValidationError


def version_gap(main: Path) -> str | None:
    try:
        installed = state.read_install_state(main / load_project_paths(main).state_path)
    except ValidationError as exc:
        return str(exc)
    if installed is None or installed.basicly_version == __version__:
        return None
    if older := scaffolds.engine_gap(installed.basicly_version):
        return older.removeprefix("engine: ")
    return (
        f"this basicly is {__version__} and basicly {installed.basicly_version} installed the "
        "repository; upgrade the repository with: basicly install"
    )


def left_alone(worktree: Path, stages: list[str]) -> str | None:
    if not (worktree / ".git").exists() or not (gap := version_gap(main_checkout(worktree))):
        return None
    missing = ", ".join(missing_hook_installations(worktree, stages))
    lost = f"; the basicly launcher is not in {missing}" if missing else ""
    return f"hooks: left as they are{lost}; {gap}"


def refuse_conflict(main: Path, stages: list[str]) -> None:
    if version_gap(main):
        return
    try:
        hook_installation_writes(main, stages, load_project_paths(main).core_root / "hooks")
    except ValueError as exc:
        raise RuntimeError(f"no worktree was made: {exc}") from exc
