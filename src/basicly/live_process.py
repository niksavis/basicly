from __future__ import annotations

import os
from collections.abc import Collection, Iterator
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


def _beside(found: Collection[int]) -> Iterator[int]:
    group = _stat(os.getpid())[2]
    for entry in PROC.glob("[0-9]*"):
        try:
            fields = _stat(int(entry.name))
        except OSError, ValueError:
            continue
        if fields[2] == group and int(fields[1]) in found:
            yield int(entry.name)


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
    return frozenset({*found, *_beside(found)})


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
