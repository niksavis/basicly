from __future__ import annotations

import importlib.util
import shlex
import sys
import time
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent


def _load(name: str) -> Any:
    key = "basicly_tracker_kit_" + name
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, _HERE / (name + ".py"))
    if spec is None or spec.loader is None:
        raise ImportError("the tracker kit's " + name + ".py is missing from beside vault_judge.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


git_runner = _load("git_runner")
vault_clone = _load("vault_clone")
events = vault_clone.events
vault_copy = vault_clone.vault_copy
vault_sum = vault_copy.vault_sum

TIMEOUT = git_runner.DEFAULT_TIMEOUT
POLL = 0.1
_BUSY = (
    "another command brings the local copy of the shared events up to date and did not end "
    "within {:.0f} s; run this command again"
)


class DamagedError(events.LedgerError):
    pass


class BusyError(events.LockUnavailableError):
    pass


def _repair_command(clone: Any) -> str:
    state = str(clone.folder.parent.parent)
    return shlex.join(["fsck", "--repair", "--vault", clone.url, "--state", state])


def _vouched(clone: Any) -> tuple[bytes, Any]:
    held = vault_sum.read(clone.folder)
    raw = vault_copy.raw_events(clone)
    return raw, held if held is not None and vault_sum.fits(held, raw) else None


def _vouch(clone: Any, head: str, raw: bytes, *, plain: bool) -> None:
    vault_sum.write(clone.folder, vault_sum.of(head, raw, plain=plain))


def _found(clone: Any, commits: list[str], parents: dict, stop: dict | None) -> tuple:
    _ids, _held, stop, found = vault_copy.verdicts(clone, commits, stop, parents)
    return found, vault_copy.lines_of(found).encode("utf-8"), stop


def _grown(clone: Any, seen: str, raw: bytes, chain: list[str], parents: dict) -> bool:
    held = vault_sum.read(clone.folder)
    if held is None or held.head not in chain or not vault_sum.starts(held, raw):
        return False
    new = chain[chain.index(held.head) + 1 : chain.index(seen) + 1]
    found, lines, _stop = _found(clone, new, parents, None)
    if raw[held.size :] != lines:
        return False
    _vouch(clone, seen, raw, plain=held.plain and vault_sum.plain(found))
    return True


def _compare(clone: Any, seen: str, raw: bytes, head: str) -> bool:
    parents = vault_clone.vault_shapes.first_parent_entries(clone.bare, head)
    if seen not in parents:
        parents = vault_clone.vault_shapes.first_parent_entries(clone.bare, seen)
    chain = list(parents)
    if _grown(clone, seen, raw, chain, parents):
        return True
    begins = chain.index(seen) + 1
    found, lines, stop = _found(clone, chain[:begins], parents, None)
    if raw == lines:
        _vouch(clone, seen, raw, plain=vault_sum.plain(found))
        return True
    _later, more, _stop = _found(clone, chain[begins:], parents, stop)
    whole, _end, _torn = raw.rpartition(b"\n")
    present = {line for line in whole.split(b"\n") if line}
    known = {*lines.split(b"\n")}
    if (known - {b""}) - present or present - known - {*more.split(b"\n")}:
        raise DamagedError(
            "the local copy of the shared events lost or changed lines that Git holds; "
            f"run {_repair_command(clone)}, then run this command again"
        )
    return False


def _judged(clone: Any) -> tuple[bytes, Any]:
    raw, good = _vouched(clone)
    if good is not None or not (clone.bare / "HEAD").is_file():
        return raw, good
    head = vault_clone.ref(clone, vault_clone.HEAD_REF, git_runner.run, TIMEOUT)
    if not head:
        return raw, None
    seen = vault_clone.ref(clone, vault_clone.SEEN_REF, git_runner.run, TIMEOUT)
    covers = vault_copy.read(clone.folder / vault_copy.COVERS_NAME).strip()
    if not seen or covers != seen or not _compare(clone, seen, raw, head):
        vault_clone.restore(clone, git_runner.run, TIMEOUT)
    return _vouched(clone)


def lines(clone: Any, *, wait: float | None = None, locked: bool = False) -> tuple[bytes, Any]:
    limit = vault_clone.LOCK_WAIT if wait is None else wait
    end = time.monotonic() + limit
    while True:
        raw, good = _vouched(clone)
        if good is not None or not clone.folder.is_dir():
            return raw, good
        if locked:
            return _judged(clone)
        try:
            with events.LedgerLock(clone.folder / "fetch", timeout_s=0):
                return _judged(clone)
        except events.LockUnavailableError:
            left = end - time.monotonic()
        if left <= 0:
            raise BusyError(_BUSY.format(limit))
        time.sleep(min(POLL, left))
