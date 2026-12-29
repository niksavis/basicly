from __future__ import annotations

import os
from collections.abc import Collection
from contextlib import suppress
from pathlib import Path

PROC = Path("/proc")
HOST_STARTERS = frozenset({"systemd", "init"})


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
    return first.strip() in HOST_STARTERS and not alive(pid)


def _pipes(pid: int, *numbers: int) -> set[str]:
    found = set()
    for number in numbers:
        with suppress(OSError):
            found.add(str((PROC / str(pid) / "fd" / str(number)).readlink()))
    return {one for one in found if one.startswith("pipe:")}


def _readers(started: Collection[int]) -> set[int]:
    own, groups = os.getpid(), set()
    for pid in started:
        with suppress(OSError, ValueError):
            groups.add(_stat(pid)[2])
    ends = {}
    for entry in PROC.glob("[0-9]*"):
        with suppress(OSError, ValueError):
            pid = int(entry.name)
            if _stat(pid)[2] in groups:
                ends[pid] = (_pipes(pid, 0), _pipes(pid, 1, 2))
    found, todo = {own}, [own]
    while todo:
        _, written = ends.get(todo.pop(), (set(), set()))
        near = {pid for pid, (read, _) in ends.items() if read & written}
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
    return frozenset(found | _readers(found))


def _identity(path: Path) -> tuple[int, int]:
    found = path.stat()
    return found.st_dev, found.st_ino


def _works_in(cwd: Path, target: Path) -> bool:
    if cwd.readlink().is_relative_to(target):
        return True
    wanted, here = _identity(target), cwd
    last, now = None, _identity(here)
    while now not in (wanted, last):
        here = here / ".."
        last, now = now, _identity(here)
    return now == wanted


def _stands_in(process: Path, target: Path) -> bool:
    seen = set()
    for cwd in process.glob("task/[0-9]*/cwd"):
        with suppress(OSError):
            if (place := cwd.readlink()) not in seen:
                seen.add(place)
                if _works_in(cwd, target):
                    return True
    return False


def inside(folder: Path, skip: Collection[int] = ()) -> str:
    target = folder.resolve()
    ignored = {os.getpid(), *skip}
    for entry in sorted(PROC.glob("[0-9]*")):
        try:
            if int(entry.name) in ignored or not _stands_in(entry, target):
                continue
            name = (entry / "comm").read_text(encoding="utf-8", errors="replace").strip()
        except OSError, ValueError:
            continue
        return f"{name} (pid {entry.name})"
    return ""


def refuse(lane: Path) -> None:
    if used := inside(lane, callers()):
        raise SystemExit(
            f"worktree {lane.name!r} not removed: a live session works in it: {used}; "
            "end it, then clean up again"
        )
