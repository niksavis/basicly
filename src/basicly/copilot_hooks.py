from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import TYPE_CHECKING

from .codex_hooks import GUARD_SCRIPT, LAUNCHER
from .hooks import copilot_hook_specs, load_hook_specs, selected_hook_specs
from .lefthook_config import INTERPRETER as HOOK_PYTHON
from .projection import SyncResult, sync_file

if TYPE_CHECKING:
    from .lefthook_config import HookSpec

HOOKS_DIR = Path(".github/hooks")
CONFIG = HOOKS_DIR / "basicly.json"
RETIRED_PREFIX = "basicly-"
EVENTS = {
    "posttooluse": "postToolUse",
    "pretooluse": "preToolUse",
    "sessionstart": "sessionStart",
}
GUARD_EVENTS = {"pretooluse": "pre"}


def guarded(spec: HookSpec) -> bool:
    return spec.dispatch == "guard" and spec.stage in GUARD_EVENTS


def guard_entry(hooks_relpath: str, stage: str) -> dict:
    tail = f'-c "{LAUNCHER}" "{hooks_relpath}/{GUARD_SCRIPT}" copilot {GUARD_EVENTS[stage]}'
    return {"type": "command", "bash": f"python3 {tail}", "powershell": f"py -3.14 {tail}"}


def runtime_entry(hooks_relpath: str, stage: str) -> dict:
    script = f"{hooks_relpath}/lefthook-runtime.py"
    return {
        "type": "command",
        "bash": f"{HOOK_PYTHON} {shlex.quote(script)} copilot {stage}",
        "powershell": f"{HOOK_PYTHON} '{script}' copilot {stage}",
    }


def render(specs: list[HookSpec], hooks_relpath: str) -> str:
    hooks: dict[str, list[dict]] = {}
    for spec in specs:
        event = EVENTS.get(spec.stage)
        if event is None:
            raise ValueError(
                f"copilot hook '{spec.id}' has stage {spec.stage!r}; allowed: {sorted(EVENTS)}"
            )
        entry = (
            guard_entry(hooks_relpath, spec.stage)
            if guarded(spec)
            else runtime_entry(hooks_relpath, spec.stage)
        )
        if entry not in hooks.setdefault(event, []):
            hooks[event].append(entry)
    return json.dumps({"version": 1, "hooks": hooks}, indent=2) + "\n"


def _selected(selection: frozenset[str] | None) -> list[HookSpec]:
    return selected_hook_specs(copilot_hook_specs(load_hook_specs()), selection)


def _retired(repo_root: Path) -> list[Path]:
    folder = repo_root / HOOKS_DIR
    return sorted(folder.glob(f"{RETIRED_PREFIX}*.json")) if folder.is_dir() else []


def sync_copilot_hooks(
    repo_root: Path, core_hooks_dir: Path, selection: frozenset[str] | None = None
) -> SyncResult:
    specs = _selected(selection)
    result = SyncResult()
    path = repo_root / CONFIG
    if specs:
        sync_file(path, render(specs, core_hooks_dir.as_posix()).encode("utf-8"), result)
    elif path.exists():
        path.unlink()
        result.written.append(path)
    for stale in _retired(repo_root):
        stale.unlink()
        result.written.append(stale)
    return result


def check_copilot_hooks(
    repo_root: Path, core_hooks_dir: Path, selection: frozenset[str] | None = None
) -> list[tuple[Path, str]]:
    specs = _selected(selection)
    path = repo_root / CONFIG
    mismatches: list[tuple[Path, str]] = []
    if specs:
        wanted = render(specs, core_hooks_dir.as_posix()).encode("utf-8")
        if not path.exists():
            mismatches.append((path, "missing"))
        elif path.read_bytes() != wanted:
            mismatches.append((path, "content mismatch"))
    elif path.exists():
        mismatches.append((path, "not in the catalog (stale managed hook file)"))
    mismatches.extend(
        (stale, "not in the catalog (stale managed hook file)") for stale in _retired(repo_root)
    )
    return mismatches


def remove_copilot_hooks(repo_root: Path) -> int:
    folder = repo_root / HOOKS_DIR
    if not folder.is_dir():
        return 0
    found = [
        *_retired(repo_root),
        *([folder / CONFIG.name] if (folder / CONFIG.name).exists() else []),
    ]
    for path in found:
        path.unlink()
    if not any(folder.iterdir()):
        folder.rmdir()
    return len(found)
