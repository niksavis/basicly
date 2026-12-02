from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

import runner
from orch_lessons.log import RefusedError

from orch_state import overseer, store

INPUT_MAX = 1_000_000
BLOCK = 2
Probe = Callable[[], dict[str, object]]
GATED = frozenset({"SessionStart", "PreToolUse"})
SUBAGENT = (
    "Overseer refused: the overseer agent runs only as the main session, "
    f"started with: {overseer.START_LINE}. Run: orch overseer check"
)


def process(start: int) -> dict[str, object]:
    found = store.vendor_process(start)
    if found is None:
        return {}
    pid, began, _vendor = found
    return {"pid": pid, "pid_start": began}


def decide(
    event: dict[str, object],
    environ: dict[str, str],
    clock: store.Clock = store.utc_now,
    place: overseer.Place | None = None,
    probe: Probe | None = None,
) -> str | None:
    if event.get("agent_type") != overseer.ROLE or event.get("hook_event_name") not in GATED:
        return None
    if event.get("agent_id"):
        return SUBAGENT
    session, where = event.get("session_id"), event.get("cwd")
    if not isinstance(session, str) or not session:
        return "Overseer refused: the hook event names no session id. Run: orch overseer check"
    cwd = Path(where) if isinstance(where, str) and where else Path.cwd()
    root = store.find(cwd, environ)
    if root is None:
        return (
            f"Overseer refused: no orchestrator store above {cwd}; start it in the workspace. "
            "Run: orch overseer check"
        )
    now = clock()
    held = overseer.seat(root)
    if held.get("session") == session and held.get("lease_until"):
        return overseer.renew(root, session, now)
    found = probe() if probe is not None else process(os.getppid())
    return overseer.admit(
        root, session, now, place or overseer.Place(store.alive, store.host()), found
    )


def run(raw: str, environ: dict[str, str]) -> tuple[int, str]:
    try:
        event = json.loads(raw[:INPUT_MAX])
    except ValueError:
        return 0, ""
    if not isinstance(event, dict):
        return 0, ""
    try:
        refused = decide(event, environ)
    except (RefusedError, OSError, ValueError, TypeError, KeyError, AttributeError) as failed:
        gated = event.get("agent_type") == overseer.ROLE
        refused = (
            f"Overseer refused: the seat check failed ({type(failed).__name__}). "
            "Run: orch overseer check"
            if gated
            else None
        )
    if refused is None:
        return 0, ""
    if event.get("hook_event_name") == "SessionStart":
        return 0, refused
    return BLOCK, refused


def main() -> int:
    code, text = run(sys.stdin.read(INPUT_MAX + 1), runner.environ())
    if text:
        print(text, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
