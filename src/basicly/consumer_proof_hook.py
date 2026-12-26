from __future__ import annotations

import hashlib
import json
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

CONFIG = Path(".basicly-tracker.toml")
MARKER = Path(".basicly") / "ledger"
KIT_CLI = Path(".basicly") / "core" / "kit" / "tracker" / "cli.py"
DIGEST = "vault_digest"
STAGE = ["git", "add", "-A"]
PRE_COMMIT = ["git", "hook", "run", "--ignore-missing", "pre-commit"]
DIFF = ["git", "diff", "--exit-code", "--stat"]
UNSTAGED = (DIFF, ["git", "add", "--intent-to-add", "."], DIFF)
REPAIR = "hook-repair"
REMOVED = [
    *["git", "-c", "core.quotePath=false", "diff", "--cached", "--no-renames"],
    *["--diff-filter=D", "--name-only"],
]
SUMMARY = re.compile(r"^summary: \(done in [^)]*\)$")
PASSED = re.compile("^✔\N{VARIATION SELECTOR-16}? \\S")
FAILED = re.compile(r"^🥊 ([^\s:]+)(?=[\s:]|$)")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
VAULT_LINE = re.compile(r'^(\s*vault\s*=\s*)"[^"]*"', re.MULTILINE)


class Step(Protocol):
    def __call__(self, name: str, argv: list[str], extra: dict[str, str] | None = None) -> bool: ...


@dataclass(frozen=True)
class Repair:
    command: str
    refusal: str
    removed: tuple[str, ...]
    run: tuple[tuple[str, ...], ...]

    def shown(self) -> str:
        return (
            f"its pre-commit hook refused, so a manual step was needed: "
            f"{'; '.join(shlex.join(argv) for argv in self.run)}; "
            f"it removed {', '.join(self.removed)}"
        )


def wanted(repair: Repair, output: str) -> bool:
    lines = [ANSI.sub("", line).strip() for line in output.splitlines()]
    starts = [number for number, line in enumerate(lines) if SUMMARY.match(line)]
    if len(starts) != 1 or not any(repair.refusal in line for line in lines[: starts[0]]):
        return False
    results = [line for line in lines[starts[0] + 1 :] if line]
    failed = [found[1] for line in results if (found := FAILED.match(line))]
    passed = [line for line in results if PASSED.match(line)]
    return failed == [repair.command] and len(passed) + len(failed) == len(results)


def nothing_unstaged(step: Step) -> bool:
    return all(step("unstaged", argv) for argv in UNSTAGED)


def hooked(
    clone: Path, step: Step, repair: Repair | None, extra: dict[str, str] | None = None
) -> bool:
    log = clone.parent / f"{clone.name}.log"

    def told(name: str, argv: list[str]) -> tuple[bool, str]:
        before = log.stat().st_size if log.is_file() else 0
        passed = step(name, argv, extra)
        output = log.read_bytes()[before:] if log.is_file() else b""
        return passed, output.decode("utf-8", "replace")

    def removed() -> set[str] | None:
        passed, output = told("removed", REMOVED)
        return set(output.splitlines()[1:]) if passed else None

    if not step("stage", STAGE):
        return False
    passed, output = told("pre-commit", PRE_COMMIT)
    if passed or repair is None or not wanted(repair, output) or not nothing_unstaged(step):
        return passed
    before = removed()
    if before is None or not all(step(REPAIR, [*argv], extra) for argv in repair.run):
        return False
    after = removed()
    if after is None or after - before != set(repair.removed):
        return False
    return step("pre-commit", PRE_COMMIT, extra)


def prove(clone: Path, vault: str, step: Step, repair: Repair | None = None) -> bool:
    prover = with_local_vault if vault else hooked
    return prover(clone, step, repair) and nothing_unstaged(step)


def with_local_vault(clone: Path, step: Step, repair: Repair | None) -> bool:
    local = clone.parent / f"{clone.name}-vault.git"
    folder = str(clone.parent / f"{clone.name}-state")
    state = {"XDG_STATE_HOME": folder, "BASICLY_TRACKER_STATE": folder}
    made = step("vault", ["git", "init", "-q", "--bare", str(local)]) and step(
        "vault",
        [sys.executable, str(KIT_CLI), "vault-init", "--vault", str(local), "--yes"],
        state,
    )
    if not made:
        return False
    held = {path: path.read_bytes() for path in (clone / CONFIG, clone / MARKER) if path.is_file()}
    redirect(clone, local.as_posix())
    passed = hooked(clone, step, repair, state)
    for path, content in held.items():
        path.write_bytes(content)
    return step("restore", ["git", "add", *(str(path) for path in held)]) and passed


def redirect(clone: Path, local: str) -> None:
    config, marker = clone / CONFIG, clone / MARKER
    text = VAULT_LINE.sub(lambda line: f'{line[1]}"{local}"', config.read_text(encoding="utf-8"))
    config.write_text(text, encoding="utf-8")
    if marker.is_file():
        value = json.loads(marker.read_text(encoding="utf-8"))
        value[DIGEST] = hashlib.sha256(local.encode("utf-8")).hexdigest()
        marker.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
