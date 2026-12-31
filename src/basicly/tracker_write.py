from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

from . import (
    cleanup_registry,
    lane_sweep,
    own_cleanup,
    removal_log,
    tracker,
    tracker_argv,
    ui,
    write_verbs,
)

if TYPE_CHECKING:
    import argparse

LANE_WAITS = "its lane waits for the post-merge cleanup"
CLOSE_COMMAND = "basicly tracker write close"


def cmd_write(args: argparse.Namespace) -> int:
    argv = [arg for arg in (args.argv or []) if arg != "--"]
    if not argv:
        ui.say("tracker write: name a subcommand, e.g. `-- close b-1`")
        return 2
    if argv[0] == "create":
        record = tracker.create_record(Path.cwd(), argv)
        ui.say(json.dumps({"id": record}) if "--json" in argv else f"created: {record}")
        _warn_owed(record)
        return 0
    if argv[0] == "close" and len(argv) > 1:
        _say_criteria(argv[1])
    return _record(argv)


def _record(argv: list[str]) -> int:

    try:
        receipt = tracker.write(Path.cwd(), argv)
    except RuntimeError as exc:
        ui.fail(f"not recorded: {exc}")
        if getattr(exc.__cause__, "retryable", False):
            ui.fail("  the ledger took no part of this write, so running it again is safe")
        return 1
    if receipt.landed:
        ui.say(f"recorded: {'; '.join(receipt.landed)}")
        if receipt.replayed:
            ui.say(f"  and {receipt.replayed} fact(s) the ledger already held")
        if argv[0] == "close":
            _cleanup_after_close()
            _sweep_after_close(
                tracker_argv.positionals(argv, write_verbs.VALUE_FLAGS["close"])[1:2]
            )
        return 0
    ui.say(f"already recorded, so nothing was appended: {' '.join(argv)}")
    ui.say("  the ledger already holds this exact event; the record still reads as it did")
    ui.say(
        f"  if you mean to record it a second time, add {tracker_argv.REPEAT_FLAG} — which "
        f"appends once more every time it is run, and is not idempotent"
    )
    return 1


def _cleanup_after_close() -> None:
    cwd = Path.cwd()
    with contextlib.suppress(RuntimeError, ValueError, OSError):
        common = cleanup_registry.common_dir(cwd)
        if common is None:
            return
        done = own_cleanup.closed_records(cwd)
        cause = removal_log.Cause(removal_log.remover(CLOSE_COMMAND))
        for line in cleanup_registry.prune(common, done, lambda _name: LANE_WAITS, cause=cause):
            ui.say(line)


def _sweep_after_close(named: list[str]) -> None:
    try:
        common = cleanup_registry.common_dir(Path.cwd())
    except RuntimeError, ValueError, OSError:
        return
    if common is None:
        return
    for record in named:
        for line in lane_sweep.after_close(Path.cwd(), record, os.environ):
            ui.say(line)


def _warn_owed(record: str) -> None:

    with contextlib.suppress(RuntimeError, ValueError, OSError):
        report = tracker.owed_of(Path.cwd(), record)
        owed = report.get("blocking")
        blocking = [str(one) for one in owed] if isinstance(owed, list) else []
        if blocking:
            ui.warn(f"{record} is not ready: it owes {', '.join(blocking)}; claim refuses it")
            ui.warn(f"  {report.get('remedy')}")
            ui.warn(f"  fix it with `basicly tracker write -- update {record} ...`")


def _say_criteria(record: str) -> None:

    with contextlib.suppress(RuntimeError, ValueError, OSError):
        held = tracker.read_record(Path.cwd(), record) or {}
        criteria = str(held.get("acceptance_criteria") or "").strip()
        if criteria:
            ui.say(f"closing {record}, which asked for:")
            for line in criteria.splitlines():
                ui.say(f"  {line}")
