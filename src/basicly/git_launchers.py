from __future__ import annotations

import os
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from .lefthook_config import GIT_HOOK_MARKER
from .legacy_hooks import BACKUP, foreign_git_hook

HEAD = [b"#!/bin/sh", f"# {GIT_HOOK_MARKER}".encode()]
KEPT = (".basicly-original", ".basicly-foreign")
RENAMED = (".legacy", ".old")


@dataclass(frozen=True)
class Choice:
    back_up: Collection[str] = ()
    keep: Collection[str] = ()


def wrote_launcher(path: Path) -> bool:
    return path.is_file() and path.read_bytes().splitlines()[:2] == HEAD


def missing_launchers(directory: Path, stages: list[str]) -> list[str]:
    return [stage for stage in stages if not wrote_launcher(directory / stage)]


def calls_lefthook(path: Path, stage: str) -> bool:
    if not path.is_file() or wrote_launcher(path):
        return False
    lines = foreign_git_hook(stage, path.read_bytes()).lower().splitlines()
    return any(b"lefthook" in line and not line.lstrip().startswith(b"#") for line in lines)


def to_back_up(directory: Path, stage: str) -> list[Path]:
    path, saved = directory / stage, directory / f"{stage}.basicly-original"
    kept = [held for end in KEPT if (held := directory / f"{stage}{end}").is_file()]
    if not path.is_file() or wrote_launcher(path):
        return kept
    return [path, *kept] if calls_lefthook(saved, stage) else [path]


def nothing_to_back_up(directory: Path, choice: Choice) -> str | None:
    empty = [stage for stage in choice.back_up if not to_back_up(directory, stage)]
    if not empty:
        return None
    return f"no hook to back up in {', '.join(empty)}: the basicly launcher keeps no hook there"


def refusal(
    directory: Path, stages: list[str], command: str, choice: Choice | None = None
) -> str | None:
    chosen = {*choice.back_up, *choice.keep} if choice else set()
    open_stages = [
        stage
        for stage in stages
        if stage not in chosen and calls_lefthook(directory / stage, stage)
    ]
    if not open_stages:
        return None
    names = " ".join(open_stages)
    earlier = [
        stage
        for stage in open_stages
        if calls_lefthook(directory / f"{stage}.basicly-original", stage)
    ]
    with_kept = (
        f" The hook that you kept before moves too in: {', '.join(earlier)}." if earlier else ""
    )
    return (
        f"these git hooks call Lefthook and basicly did not write them: {', '.join(open_stages)}. "
        "No git hook changed, and the basicly checks of these stages do not run.\n"
        "When Lefthook wrote them, move them to the backup folder. The basicly launcher starts "
        f"Lefthook itself.{with_kept}\n{command} --back-up {names}\n"
        "When you wrote them, keep them. Each one then runs before the basicly checks, and a "
        "Lefthook launcher that you keep runs the checks twice:\n"
        f"{command} --keep {names}"
    )


def wrong_choice(choice: Choice, stages: list[str], installs: bool) -> str | None:
    if (choice.back_up or choice.keep) and not installs:
        return "--back-up and --keep need neither --no-install nor --runtime-only"
    both = sorted({*choice.back_up} & {*choice.keep})
    if both:
        return f"--back-up and --keep both name {', '.join(both)}; name each git hook once"
    unknown = sorted({*choice.back_up, *choice.keep} - {*stages})
    if unknown:
        return f"no basicly git hook: {', '.join(unknown)}; choose from {', '.join(stages)}"
    return None


def was_installed(directory: Path, stages: list[str]) -> bool:
    if any((directory / f"{stage}{end}").exists() for stage in stages for end in KEPT):
        return True
    held = [directory / f"{stage}{end}" for stage in stages for end in ("", *RENAMED)]
    held += [path for stage in stages for path in (directory / BACKUP).glob(f"{stage}*")]
    return any(wrote_launcher(path) for path in held)


def report(directory: Path, stages: list[str], command: str) -> tuple[bool, str]:
    missing = missing_launchers(directory, stages)
    if not missing:
        return True, ""
    passed = bool(os.environ.get("CI")) and not was_installed(directory, stages)
    return passed, (
        f"{'Note: ' if passed else ''}the basicly launcher is not in these git hooks: "
        f"{', '.join(missing)}. The basicly checks of these stages do not run. Run `{command}`."
    )
