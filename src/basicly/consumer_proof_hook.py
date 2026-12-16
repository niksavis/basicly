from __future__ import annotations

import hashlib
import json
import re
import sys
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
VAULT_LINE = re.compile(r'^(\s*vault\s*=\s*)"[^"]*"', re.MULTILINE)


class Step(Protocol):
    def __call__(self, name: str, argv: list[str], extra: dict[str, str] | None = None) -> bool: ...


def prove(clone: Path, vault: str, step: Step) -> bool:
    if vault:
        passed = with_local_vault(clone, step)
    else:
        passed = step("stage", STAGE) and step("pre-commit", PRE_COMMIT)
    return passed and all(step("unstaged", argv) for argv in UNSTAGED)


def with_local_vault(clone: Path, step: Step) -> bool:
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
    passed = step("stage", STAGE) and step("pre-commit", PRE_COMMIT, state)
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
