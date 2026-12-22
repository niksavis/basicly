from __future__ import annotations

import importlib.util
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent


def _load(file_name: str, module_name: str) -> Any:

    cached = sys.modules.get(module_name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(module_name, _HERE / file_name)
    if spec is None or spec.loader is None:
        raise ImportError(f"the tracker kit's {file_name} is missing from beside {__file__}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


git_runner = _load("git_runner.py", "basicly_tracker_kit_git_runner")
events = _load("events.py", "basicly_tracker_kit_events")
vault_clone = _load("vault_clone.py", "basicly_tracker_kit_vault_clone")
vault_queue = _load("vault_queue.py", "basicly_tracker_kit_vault_queue")
vault_share = _load("vault_share.py", "basicly_tracker_kit_vault_share")
vault_push_guard = _load("vault_push_guard.py", "basicly_tracker_kit_vault_push_guard")

OUTRUN = "another clone wrote first; these events are saved and go with the next write"
SETTLE_LEAST = 1.0

Runner = Callable[..., str]
Clock = Callable[[], float]


def _onto(head: str, runner: Runner) -> Runner:
    def run(args: list[str], cwd: Path, **options: Any) -> str:
        return runner(args, cwd, env={vault_push_guard.ONTO_VARIABLE: head}, **options)

    return run


def _outrun(clone: Any, plan: Any, runner: Runner, budget: float, known: str) -> dict | None:
    fetched = vault_share._share_head(clone, plan, runner, budget, fresh=False)
    if fetched.get("retracted"):
        raise vault_share.dropped(clone)
    if not fetched.get("fetched", True) or fetched["head"] == known:
        return None
    vault_clone.vault_trouble.passed(clone, "push")
    left = len(vault_share.prune(clone))
    return {"shared": 0, "head": fetched["head"], "pending": left, "outrun": OUTRUN}


def share(
    clone: Any,
    state: Path,
    *,
    plan: Any,
    runner: Runner = git_runner.run,
    clock: Clock = time.monotonic,
) -> dict[str, object]:

    started = clock()
    stamped = vault_share._stamping(clone, runner)

    def left() -> float:
        return vault_share._budget(plan, started, clock)

    with events.LedgerLock(clone.folder / vault_share.SHARE_LOCK, timeout_s=plan.lock_wait):
        waited = round(clock() - started, 3)
        head = vault_clone._covered_head(clone, stamped, left())
        if head and not vault_clone.unrepaired(clone, stamped, left()):
            return _push_known(clone, state, plan, stamped, (head, waited, left))
    return vault_share.share(clone, state, plan=plan, runner=runner, clock=clock)


def _push_known(clone: Any, state: Path, plan: Any, runner: Runner, known: tuple) -> dict:
    head, waited, left = known
    if not vault_share.prune(clone):
        return vault_share._idle_share(clone, waited)
    stop = vault_clone.ended(clone)
    if stop is not None:
        return vault_share._stopped(head, stop, clone)
    writer = vault_queue.writer_of(state)
    batch = [line for line in vault_share.prune(clone) if line.get("writer") == writer]
    if not batch:
        return vault_share._pending_share(clone, head, 0, waited, 0.0)

    def git(args: list[str], **options: Any) -> str:
        return runner(args, clone.bare, timeout=left(), **options)

    builder = vault_share._BatchBuilder(clone, writer, urgent=True)
    commit, batch = builder.latest(head, batch, git, left)
    if not batch:
        return vault_share._pending_share(clone, head, 0, waited, 0.0)
    try:
        vault_share._push(clone, commit, _onto(head, runner), left(), plan.wall)
    except git_runner.GitRunnerError as exc:
        if "signature" in str(getattr(exc, "stderr", "")).lower():
            raise vault_share.ShareError(vault_share.SIGNED_ONLY) from None
        outrun = _outrun(clone, plan, runner, left(), head)
        if outrun is not None:
            return outrun
        raise vault_share.DeadlineError(vault_share._push_failure(exc, 1, len(batch))) from None
    vault_clone.durable(clone.folder / vault_share.SHARED_AT, f"{plan.wall()}\n")
    vault_clone.settle(clone, runner=runner, timeout=SETTLE_LEAST, lock_wait=SETTLE_LEAST)
    return vault_share._pending_share(clone, commit, len(batch), waited, 0.0)
