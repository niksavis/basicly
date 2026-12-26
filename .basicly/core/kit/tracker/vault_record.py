from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent


def _load(name: str) -> Any:
    key = "basicly_tracker_kit_" + name
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, _HERE / (name + ".py"))
    if spec is None or spec.loader is None:
        raise ImportError(
            "the tracker kit's " + name + ".py is missing from beside vault_record.py"
        )
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


vault_clone = _load("vault_clone")
vault_fold = _load("vault_fold")

_CONFIG = f'"kind": "{vault_fold.CONFIG}"'.encode()
_CHANGES = frozenset({vault_fold.CLAIM, vault_fold.TAKE, vault_fold.UNASSIGN, vault_fold.STATUS})


class _WholeError(Exception):
    pass


def _named(key: str, value: str) -> bytes:
    return f'"{key}": {json.dumps(value)}'.encode()


def _starts(raw: bytes, needle: bytes) -> Iterator[int]:
    at = raw.find(needle)
    while at >= 0:
        yield raw.rfind(b"\n", 0, at) + 1
        end = raw.find(b"\n", at)
        at = raw.find(needle, end) if end >= 0 else -1


def _line(raw: bytes, start: int) -> bytes:
    end = raw.find(b"\n", start)
    return raw[start:] if end < 0 else raw[start:end]


def _first(raw: bytes, start: int, event: dict[str, Any]) -> bool:
    name = event.get("id")
    if not isinstance(name, str) or not name:
        raise _WholeError
    first = raw.rfind(b"\n", 0, max(raw.find(_named("id", name)), 0)) + 1
    if first != start and _line(raw, first) != _line(raw, start):
        raise _WholeError
    return first == start


def _changes(event: dict[str, Any]) -> bool:
    kind = event.get("kind")
    return kind in _CHANGES or kind == vault_fold.CONFIG or event.get("fold") is True


def _events(raw: bytes, record: str) -> Iterator[dict[str, Any]]:
    starts = {*_starts(raw, _named("record", record)), *_starts(raw, _CONFIG)}
    for start in sorted(starts):
        event = json.loads(_line(raw, start))
        mine = event.get("kind") == vault_fold.CONFIG or event.get("record") == record
        if mine and (not _changes(event) or _first(raw, start, event)):
            yield event


def _lines(clone: Any) -> bytes:
    path = clone.folder / vault_clone.EVENTS_NAME
    raw = path.read_bytes() if path.exists() else b""
    names = clone.folder / vault_clone.VALID_NAME
    count = raw.count(b"\n")
    known = names.read_bytes().count(b"\n") if names.exists() else 0
    whole = count == raw.count(b"}\n") == known and count == (b"\n" + raw).count(b"\n{")
    if not whole or (raw and not raw.endswith(b"\n")):
        raise _WholeError
    return raw


def state(clone: Any, record: str) -> Any:
    try:
        return vault_fold.fold(_events(_lines(clone), record)).records.get(record)
    except _WholeError:
        return vault_fold.fold(vault_clone.valid_events(clone)).records.get(record)
