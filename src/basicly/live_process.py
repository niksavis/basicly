from __future__ import annotations

import os
from collections.abc import Collection
from contextlib import suppress
from pathlib import Path

PROC = Path("/proc")
HOST_STARTERS = ("systemd", "init")


def _stat(pid: int) -> list[str]:
    text = (PROC / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
    return text[text.rindex(")") + 2 :].split()


def alive(pid: int, began: object = None) -> bool:
    if not (PROC / "self" / "stat").is_file():
        return True
    try:
        fields = _stat(pid)
    except OSError, ValueError:
        return False
    return not isinstance(began, int) or not began or int(fields[19]) == began


def ended(pid: int) -> bool:
    try:
        first = (PROC / "1" / "comm").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return first.startswith(HOST_STARTERS) and not alive(pid)


def _pipes(pid: int, *numbers: int) -> set[str]:
    found = set()
    for number in numbers:
        with suppress(OSError):
            found.add(str((PROC / str(pid) / "fd" / str(number)).readlink()))
    return {one for one in found if one.startswith("pipe:")}


def _piped() -> set[int]:
    group, own = _stat(os.getpid())[2], os.getpid()
    ends = {}
    for entry in PROC.glob("[0-9]*"):
        with suppress(OSError, ValueError):
            pid = int(entry.name)
            if _stat(pid)[2] == group:
                ends[pid] = (_pipes(pid, 0), _pipes(pid, 1, 2))
    found, todo = {own}, [own]
    while todo:
        read, written = ends.get(todo.pop(), (set(), set()))
        near = {pid for pid, (into, out) in ends.items() if into & written or out & read}
        todo.extend(near - found)
        found |= near
    return found


def callers() -> frozenset[int]:
    if not (PROC / "self" / "stat").is_file():
        return frozenset({os.getpid()})
    found, pid = set(), os.getpid()
    while pid > 1 and pid not in found:
        found.add(pid)
        try:
            pid = int(_stat(pid)[1])
        except OSError, ValueError:
            break
    return frozenset(found | _piped())


def inside(folder: Path, skip: Collection[int] = ()) -> str:
    target = folder.resolve()
    ignored = {os.getpid(), *skip}
    for entry in sorted(PROC.glob("[0-9]*")):
        try:
            if int(entry.name) in ignored:
                continue
            if not (entry / "cwd").readlink().is_relative_to(target):
                continue
            name = (entry / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError, ValueError:
            continue
        return f"{name} (pid {entry.name})"
    return ""
