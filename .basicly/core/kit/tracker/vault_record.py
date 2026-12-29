from __future__ import annotations

import contextlib
import functools
import hashlib
import importlib.util
import json
import os
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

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
_checked: dict[Path, _Part] = {}
_answers: dict[Path, tuple[tuple, dict[str, Any]]] = {}


class _WholeError(Exception):
    pass


class DamagedError(ValueError):
    pass


class _Part(NamedTuple):
    size: int
    lines: int
    digest: str
    formed: int = 0
    rules: str = ""


_NOTHING = _Part(0, 0, hashlib.sha256().hexdigest())


def _some(value: bytes) -> bytes:
    return rb"(?:" + value + rb"(?:, " + value + rb")*+)?+"


@functools.cache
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


@functools.cache
def _rules() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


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
        good = _line_form().match(raw, at)
        at = good.end() if good else at
        end = raw.find(b"\n", at) + 1 or len(raw)
        if at < len(raw):
            _odd(raw[at:end])
        at = end


def _result(path: Path) -> _Part:
    try:
        held = json.loads(path.read_bytes())
        size, lines, formed = (int(held[name]) for name in ("size", "lines", "formed"))
        part = _Part(size, lines, str(held["digest"]), formed, str(held["rules"]))
    except ValueError, TypeError, LookupError, OverflowError:
        return _NOTHING
    return part if part.size > 0 else _NOTHING


def _stored(clone: Any) -> dict[str, _Part]:
    while True:
        paths = vault_clone.vault_shapes.checks(clone.folder)
        found: dict[str, _Part] = {}
        for path in paths:
            with contextlib.suppress(OSError):
                found[path.name] = _result(path)
        if vault_clone.vault_shapes.checks(clone.folder) == paths:
            return found


def _file(clone: Any) -> int:
    try:
        return (clone.folder / vault_clone.EVENTS_NAME).stat().st_ino
    except OSError:
        return 0


def _formed(part: _Part) -> int:
    return part.formed if part.rules == _rules() else 0


def _keep(clone: Any, part: _Part, stored: dict[str, _Part], file: int) -> None:
    kept = max(((held, name) for name, held in stored.items()), default=(_NOTHING, ""), key=_use)
    if _use(kept)[:2] < _use((part, ""))[:2]:
        path = clone.folder / f"{vault_clone.vault_shapes.CHECKED_NAME}.{os.urandom(16).hex()}"
        try:
            vault_clone.events._publish_text(path, json.dumps(part._asdict()))
        except OSError as exc:
            raise DamagedError(
                f"cannot save the result of the check in {clone.folder}: {exc.strerror}; "
                "free space or repair the rights of this folder, then run this command again"
            ) from exc
        if _file(clone) != file:
            path.unlink(missing_ok=True)
            return
        kept = part, path.name
        with contextlib.suppress(OSError):
            now = path.stat().st_mtime
            vault_clone.vault_shapes.drop_left_checks(clone.folder, now)
    for name, held in stored.items():
        if (held, name) < kept:
            with contextlib.suppress(OSError):
                (clone.folder / name).unlink(missing_ok=True)


def _use(result: tuple[_Part, str]) -> tuple[int, int, _Part, str]:
    part, name = result
    return part.size, _formed(part), part, name


def _good(clone: Any, raw: bytes, stored: set[_Part], seen: _Part) -> tuple[_Part, str]:
    summed, start, view = hashlib.sha256(), _NOTHING, memoryview(raw)
    at = 0
    for part in sorted({*stored, seen}):
        summed.update(view[at : part.size])
        at = max(at, part.size)
        if part.size <= len(raw) and summed.hexdigest() == part.digest:
            start = max(start, part, key=lambda known: (_formed(known), known.size))
        elif part in stored:
            raise DamagedError(
                "the local copy of the shared events lost or changed lines that it held; "
                f"run fsck --repair --vault {clone.url}, then run this command again"
            )
    summed.update(view[at:])
    return start, summed.hexdigest()


def _raw(clone: Any) -> tuple[int, bytes]:
    path = clone.folder / vault_clone.EVENTS_NAME
    while True:
        file = _file(clone)
        raw = path.read_bytes() if path.exists() else b""
        if _file(clone) == file:
            return file, raw


def _content(clone: Any, seen: _Part) -> tuple[int, bytes, dict[str, _Part], _Part, str]:
    stored = _stored(clone)
    while True:
        file, raw = _raw(clone)
        try:
            return file, raw, stored, *_good(clone, raw, {*stored.values()}, seen)
        except DamagedError:
            newer = _stored(clone)
            if stored.keys() <= newer.keys():
                raise
            stored = newer


def _lines(clone: Any) -> bytes:
    file, raw, stored, start, digest = _content(clone, _checked.get(clone.folder, _NOTHING))
    lines = start.lines + raw.count(b"\n", start.size)
    whole = _Part(len(raw), lines, digest, _formed(start), _rules())
    names = clone.folder / vault_clone.VALID_NAME
    try:
        if whole.lines != (names.read_bytes().count(b"\n") if names.exists() else 0):
            raise _WholeError
        _check(raw, whole.formed)
        whole = whole._replace(formed=whole.size)
    finally:
        _checked[clone.folder] = whole
        _keep(clone, whole, stored, file)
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
