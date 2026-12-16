from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Protocol

CONFIG = Path(".basicly-tracker.toml")
MARKER = Path(".basicly") / "ledger"
KIT_CLI = Path(".basicly") / "core" / "kit" / "tracker" / "cli.py"
DIGEST = "vault_digest"
STAGE = ["git", "add", "-A"]
PRE_COMMIT = ["git", "hook", "run", "--ignore-missing", "pre-commit"]


class Step(Protocol):
    def __call__(self, name: str, argv: list[str], extra: dict[str, str] | None = None) -> bool: ...


def prove(clone: Path, vault: str, step: Step) -> bool:
    if not vault:
        return step("stage", STAGE) and step("pre-commit", PRE_COMMIT)
    local = clone.parent / f"{clone.name}-vault.git"
    state = {"XDG_STATE_HOME": str(clone.parent / f"{clone.name}-state")}
    made = step("vault", ["git", "init", "-q", "--bare", str(local)]) and step(
        "vault",
        [sys.executable, str(KIT_CLI), "vault-init", "--vault", str(local), "--yes"],
        state,
    )
    if not made:
        return False
    held = {path: path.read_bytes() for path in (clone / CONFIG, clone / MARKER) if path.is_file()}
    redirect(clone, vault, local.as_posix())
    passed = step("stage", STAGE) and step("pre-commit", PRE_COMMIT, state)
    for path, content in held.items():
        path.write_bytes(content)
    return step("restore", ["git", "add", *(str(path) for path in held)]) and passed


def redirect(clone: Path, vault: str, local: str) -> None:
    config, marker = clone / CONFIG, clone / MARKER
    config.write_text(config.read_text(encoding="utf-8").replace(vault, local), encoding="utf-8")
    if marker.is_file():
        value = json.loads(marker.read_text(encoding="utf-8"))
        value[DIGEST] = hashlib.sha256(local.encode("utf-8")).hexdigest()
        marker.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
