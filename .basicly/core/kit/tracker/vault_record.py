from __future__ import annotations

import importlib.util
import json
import re
import sys
import zlib
from collections.abc import Callable, Iterator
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
vault_seen = _load("vault_seen")

_CONFIG = f'"kind": "{vault_fold.CONFIG}"'.encode()
_CHANGES = frozenset({vault_fold.CLAIM, vault_fold.TAKE, vault_fold.UNASSIGN, vault_fold.STATUS})


_FEW = 5
_ID = b'"id": "'
_NAMES = ("id", "kind", "record")
_checked: dict[Path, tuple[int, int]] = {}
_answers: dict[Path, tuple[tuple, dict[str, Any]]] = {}


class _WholeError(Exception):
    pass


def _some(value: bytes) -> bytes:
    return rb"(?:" + value + rb"(?:, " + value + rb")*+)?+"


def _line_form() -> re.Pattern[bytes]:
    plain = rb'"[\x20\x21\x23-\x5b\x5d-\x7f]*+"'
    text = rb'"(?:[\x20\x21\x23-\x5b\x5d-\x7f]++|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*+"'
    number = rb"-?(?:0|[1-9][0-9]{0,30}+)(?:\.[0-9]{1,30}+)?+(?:e[-+]?[0-9]{1,3}+)?+"
    value = flat = text + rb"|" + number + rb"|true|false|null"
    for _depth in range(2):
        inner = rb"(?:" + value + rb")"
        pairs, items = _some(plain + rb": " + inner), _some(inner)
        value = flat + rb"|\{" + pairs + rb"\}|\[" + items + rb"\]"
    known = rb'(?!"(?:id|kind|record)": (?!' + plain + rb"))"
    pair = known + plain + rb": (?:" + value + rb")"
    return re.compile(rb"(?:\{" + _some(pair) + rb"\}\n)*+")


_FORM = _line_form()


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


def _name(event: dict[str, Any]) -> bytes:
    name = event.get("id")
    if not isinstance(name, str) or not name or name.isdigit():
        raise _WholeError
    return _named("id", name)


def _seats(raw: bytes, names: set[bytes]) -> dict[bytes, int]:
    seen: dict[bytes, int] = {}
    at = raw.find(_ID) if len(names) > _FEW else -1
    while at >= 0:
        end = raw.find(b'"', at + len(_ID))
        seen.setdefault(raw[at : end + 1], at)
        at = raw.find(_ID, end)
    return {name: seen[name] if name in seen else raw.find(name) for name in names}


def _first(raw: bytes, start: int, seat: int) -> bool:
    first = raw.rfind(b"\n", 0, max(seat, 0)) + 1
    if first != start and _line(raw, first) != _line(raw, start):
        raise _WholeError
    return first == start


def _changes(event: dict[str, Any]) -> bool:
    kind = event.get("kind")
    return kind in _CHANGES or kind == vault_fold.CONFIG or event.get("fold") is True


def _events(raw: bytes, record: str) -> Iterator[dict[str, Any]]:
    starts = {*_starts(raw, _named("record", record)), *_starts(raw, _CONFIG)}
    mine: dict[int, dict[str, Any]] = {}
    for start in sorted(starts):
        event = json.loads(_line(raw, start))
        if event.get("kind") == vault_fold.CONFIG or event.get("record") == record:
            mine[start] = event
    names = {start: _name(event) for start, event in mine.items() if _changes(event)}
    seats = _seats(raw, {*names.values()})
    for start, event in mine.items():
        if start not in names or _first(raw, start, seats[names[start]]):
            yield event


def _odd(line: bytes) -> None:
    try:
        event = json.loads(line.decode("ascii"))
    except ValueError:
        raise _WholeError from None
    named = isinstance(event, dict) and all(isinstance(event.get(key, ""), str) for key in _NAMES)
    if not named or (json.dumps(event, sort_keys=True) + "\n").encode() != line:
        raise _WholeError


def _check(raw: bytes, start: int) -> None:
    at = start
    while at < len(raw):
        good = _FORM.match(raw, at)
        at = good.end() if good else at
        end = raw.find(b"\n", at) + 1 or len(raw)
        if at < len(raw):
            _odd(raw[at:end])
        at = end


def _known(path: Path, raw: bytes) -> int:
    size, summed = _checked.get(path, (0, 0))
    same = size <= len(raw) and zlib.crc32(memoryview(raw)[:size]) == summed
    return size if same else 0


def _lines(clone: Any) -> bytes:
    path = clone.folder / vault_clone.EVENTS_NAME
    raw = path.read_bytes() if path.exists() else b""
    names = clone.folder / vault_clone.VALID_NAME
    if raw.count(b"\n") != (names.read_bytes().count(b"\n") if names.exists() else 0):
        raise _WholeError
    _check(raw, _known(path, raw))
    _checked[path] = len(raw), zlib.crc32(raw)
    return raw


def _now(clone: Any, clock: Callable[[], float]) -> tuple:
    try:
        at = (clone.folder / vault_clone.EVENTS_NAME).stat()
    except OSError:
        return ()
    return vault_seen.identity(at) if vault_seen.settled(at.st_mtime_ns, clock) else ()


def _read(clone: Any, record: str) -> Any:
    try:
        return vault_fold.fold(_events(_lines(clone), record)).records.get(record)
    except _WholeError:
        return vault_fold.fold(vault_clone.valid_events(clone)).records.get(record)


def state(clone: Any, record: str, clock: Callable[[], float] | None = None) -> Any:
    if clock is None:
        return _read(clone, record)
    now = _now(clone, clock)
    then, answers = _answers.get(clone.folder, ((), {}))
    if not now or now != then:
        answers = {}
        _answers[clone.folder] = now, answers
    if record not in answers:
        answers[record] = _read(clone, record)
    return answers[record]
