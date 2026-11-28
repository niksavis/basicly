from __future__ import annotations

import re
import sys
from pathlib import Path

from basicly.config import VerifyCheck, load_verify_config

LOCAL_MODES = frozenset({"fast", "staged"})
TEST_RUNNER = re.compile(
    r"(^|\s)(pytest|py\.test|vitest|jest)(\s|$)|\b(npm|pnpm|yarn) (run )?test\b"
)


def _runs_tests(command: tuple[str, ...] | None) -> bool:
    return bool(command) and TEST_RUNNER.search(" ".join(command or ())) is not None


def _folders(repo_root: Path, command: tuple[str, ...] | None) -> list[str]:
    return [part for part in (command or ())[1:] if (repo_root / part).is_dir()]


def check_findings(repo_root: Path, check: VerifyCheck) -> list[str]:
    found: list[str] = []
    local = sorted(LOCAL_MODES & check.modes)
    if local and _runs_tests(check.command):
        found.append(
            f"verify check {check.name!r} runs a test runner in mode {local[0]}, which the git "
            f'hooks run; set modes = ["full"] so CI runs it'
        )
    if _runs_tests(check.fix_command):
        found.append(
            f"verify check {check.name!r} has a fix_command that runs a test runner; a fix "
            "command repairs files and runs no tests"
        )
    found.extend(
        f"verify check {check.name!r} has a fix_command that names the folder {folder!r}; "
        "drop it so the pre-commit hook passes only the staged files"
        for folder in _folders(repo_root, check.fix_command)
    )
    return found


def findings(repo_root: Path) -> list[str]:
    return [
        line
        for check in load_verify_config(repo_root).checks
        for line in check_findings(repo_root, check)
    ]


def refused(repo_root: Path) -> bool:
    found = findings(repo_root)
    sys.stderr.write("".join(f"Error: {line}\n" for line in found))
    return bool(found)
