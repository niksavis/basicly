from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent


def _load(name: str) -> Any:
    key = "basicly_tracker_kit_" + name
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, _HERE / (name + ".py"))
    if spec is None or spec.loader is None:
        raise ImportError("the tracker kit's " + name + ".py is missing from beside it")
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


vault_view = _load("vault_view")
events = vault_view.events
STATE_NAME = "pending-state.json"
TEXTS = ("key", "shape", "digest")
NUMBERS = ("lines", "published_end", "real_end", "size")
RECORD = re.compile(rb'"record"\s*:\s*("(?:[^"\\]|\\.)*")')
IDENTIFIER = re.compile(rb'"id"\s*:\s*("(?:[^"\\]|\\.)*")')
COMMENT_LINE = b'"kind": "comment"'

Projection = Callable[[Any, Any, Any], tuple]


@dataclass(frozen=True)
class Source:
    want: Any
    shape: str
    lines: Sequence[bytes]
    pending: Sequence[Mapping[str, object]]
    projection: Projection


@dataclass(frozen=True)
class Built:
    data: bytes
    published_end: int
    real_end: int
    unshared: set[str]


def scoped(raw: bytes, want: Any) -> list[bytes]:
    lines = [line for line in raw.split(b"\n") if line.strip()]
    if want.all_projects:
        return lines
    mark = f'"{want.prefix}{vault_view.ids.PREFIX_SEP}'.encode()
    return [line for line in lines if mark in line or COMMENT_LINE in line]


def _names(line: Mapping[str, object]) -> set[str]:
    body = line.get(vault_view.LEDGER_FIELD)
    names = {str(line.get("record"))}
    if line.get("kind") == vault_view.LEDGER_KIND and isinstance(body, dict):
        names.add(str(body.get("record")))
    return names


def _encoded(shown: Iterable[Any]) -> bytes:
    return "".join(events.to_json(event) + "\n" for event in shown).encode("utf-8")


def _distinct(lines: Iterable[dict]) -> list[dict]:
    found: dict[str, dict] = {}
    for line in lines:
        found.setdefault(str(line.get("id") or len(found)), line)
    return list(found.values())


def _parts(lines: Iterable[dict], source: Source) -> tuple[list, list, list, set[str]]:
    want, published = source.want, _distinct(lines)
    combined, held, unshared = source.projection(published, source.pending, want)
    found = vault_view.carried(combined, want)
    shared = {event.id for event in vault_view.carried(published, want)}
    shown = vault_view.renumbered(found, held)
    real, holders = shown[: len(found)], shown[len(found) :]
    first = [event for event in real if event.id in shared]
    waiting = [event for event in real if event.id not in shared]
    return first, waiting, holders, unshared


def _joined(
    first: bytes, waiting: Sequence[Any], holders: dict[str, bytes], unshared: Any
) -> Built:
    real = first + _encoded(waiting)
    ends = b"".join(holders[record] for record in sorted(holders))
    return Built(real + ends, len(first), len(real), unshared)


def whole(source: Source) -> Built:
    first, waiting, holders, unshared = _parts(map(json.loads, source.lines), source)
    return _joined(
        _encoded(first), waiting, {event.record: _encoded([event]) for event in holders}, unshared
    )


def _digest(lines: Iterable[bytes]) -> str:
    digest = hashlib.sha256()
    for line in lines:
        digest.update(line + b"\n")
    return digest.hexdigest()


def state_of(source: Source, built: Built, key: str) -> str:
    held = {
        "key": key,
        "shape": source.shape,
        "lines": len(source.lines),
        "digest": _digest(source.lines),
        "published_end": built.published_end,
        "real_end": built.real_end,
        "size": len(built.data),
        "pending": sorted(set().union(*map(_names, source.pending))),
    }
    return json.dumps(held, sort_keys=True) + "\n"


def _is_state(held: object) -> bool:
    if not isinstance(held, dict):
        return False
    pending = held.get("pending")
    return (
        all(type(held.get(name)) is str for name in TEXTS)
        and all(type(held.get(name)) is int for name in NUMBERS)
        and isinstance(pending, list)
        and all(type(name) is str for name in pending)
        and held["lines"] >= 0
        and 0 <= held["published_end"] <= held["real_end"] <= held["size"]
    )


def _state(folder: Path, key: str, source: Source) -> dict[str, Any] | None:
    try:
        held = json.loads((folder / STATE_NAME).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not _is_state(held) or (held["key"], held["shape"]) != (key, source.shape):
        return None
    count = held["lines"]
    if count > len(source.lines) or _digest(source.lines[:count]) != held["digest"]:
        return None
    return held


def _marks(names: Iterable[object]) -> set[bytes]:
    return {json.dumps(name).encode("ascii") for name in names}


def _ids(line: Mapping[str, object]) -> set[object]:
    body = line.get(vault_view.LEDGER_FIELD)
    return {line.get("id"), body.get("id") if isinstance(body, dict) else None}


def _repeats_an_id(lines: Iterable[bytes], wanted: set[object]) -> bool:
    marks = _marks(wanted)
    return any(
        not marks.isdisjoint(IDENTIFIER.findall(line)) and _ids(json.loads(line)) & wanted
        for line in lines
    )


def _split(lines: Iterable[bytes], touched: set[str]) -> tuple[list[dict], list[bytes]]:
    marks = _marks(touched)
    mine: list[dict] = []
    others: list[bytes] = []
    for line in lines:
        if not marks.isdisjoint(RECORD.findall(line)):
            parsed = json.loads(line)
            if _names(parsed) & touched:
                mine.append(parsed)
                continue
        others.append(line)
    return mine, others


def _stored(folder: Path, size: int) -> bytes | None:
    try:
        data = (folder / events.INITIAL_LOG_NAME).read_bytes()
    except OSError:
        return None
    return data if len(data) == size else None


def grown(folder: Path, key: str, source: Source) -> Built | None:
    held = _state(folder, key, source)
    data = None if held is None else _stored(folder, held["size"])
    if held is None or data is None:
        return None
    tail = [json.loads(line) for line in source.lines[held["lines"] :]]
    touched = {*held["pending"]}.union(*map(_names, tail), *map(_names, source.pending))
    before, others = _split(source.lines[: held["lines"]], touched)
    mine = [*before, *tail, *source.pending]
    if any(len(_names(line)) > 1 for line in mine):
        return None
    first, waiting, holders, unshared = _parts([*before, *tail], source)
    used = set().union(*map(_ids, mine), (event.id for event in holders)) - {None}
    if _repeats_an_id(others, used):
        return None
    old = {event.id for event in vault_view.carried(before, source.want)}
    published = data[: held["published_end"]]
    fresh = [event for event in first if event.id not in old]
    ends = {}
    for line in data[held["real_end"] :].splitlines(keepends=True):
        end = json.loads(line)
        if end["record"] in touched:
            continue
        if end["id"] in used:
            return None
        ends[str(end["record"])] = line
    ends.update({event.record: _encoded([event]) for event in holders})
    return _joined(published + _encoded(fresh), waiting, ends, unshared)
