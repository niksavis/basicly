from __future__ import annotations

import importlib.util
import json
import re
import sys
import time
from bisect import bisect_right
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

_HERE = Path(__file__).resolve().parent


def _load(file_name: str, module_name: str) -> Any:
    cached = sys.modules.get(module_name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(module_name, _HERE / file_name)
    if spec is None or spec.loader is None:
        raise ImportError(f"the tracker kit's {file_name} is missing from beside search_log.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


events = _load("events.py", "basicly_tracker_kit_events")

BLOCK = 1 << 18
APPEND_WAITS = 4
APPEND_WAIT_S = 0.05
_CODES = (223, 304, 329, 383, 496, 894, *range(7830, 7835), 7838, 8175, 8490, *range(64256, 64263))
ALTERED = "".join(map(chr, _CODES))
_ODD = re.compile(rb"\\u(?:" + "|".join(f"{code:04x}" for code in _CODES).encode() + rb")")
_END = re.compile(rb'"record": "([^"\\]+)", "session": [^\n]*\n')
_GONE = b'"kind": "' + events.KIND_TOMBSTONE.encode() + b'"'
_ESCAPE = b"\\u"
_RUN = re.compile(r"[!-~]+")
_ASCII_LAST = 126


class DamagedLogError(events.LedgerError):
    pass


@dataclass(frozen=True)
class Needle:
    text: bytes
    before: bool = False
    after: bool = False

    def stands(self, data: bytes, at: int) -> bool:
        end = at + len(self.text)
        return (not self.before or data[max(0, at - 6) : at].startswith(_ESCAPE)) and (
            not self.after or _ESCAPE in data[end : end + 3]
        )


def needle(term: str) -> Needle:
    runs = sorted(_RUN.finditer(term), key=lambda found: found.start() - found.end())
    if not runs:
        return Needle(_ESCAPE)
    run = runs[0]
    before, after = term[: run.start()][-1:], term[run.end() :][:1]
    return Needle(
        json.dumps(run[0])[1:-1].encode(),
        before > chr(_ASCII_LAST),
        after > chr(_ASCII_LAST),
    )


@dataclass
class Scan:
    owners: list[bytes] = field(default_factory=list)
    ends: list[int] = field(default_factory=list)
    gone: set[bytes] = field(default_factory=set)
    odd: dict[bytes, set[int]] = field(default_factory=dict)
    holding: list[dict[bytes, set[int]]] = field(default_factory=list)


class Log:
    def __init__(self, stream: BinaryIO, name: str) -> None:
        self.stream = stream
        self.name = name
        self.scan = Scan()
        self.lines_parsed = 0

    def read(self, needles: Sequence[Needle]) -> Scan:
        self.scan = Scan(holding=[{} for _ in needles])
        base = 0
        for data in self._blocks():
            self._block(data, base, needles)
            base += len(data)
        return self.scan

    def _blocks(self) -> Iterator[bytes]:
        rest = b""
        waits = 0
        while True:
            got = self.stream.read(BLOCK)
            if got:
                data = rest + got
                cut = data.rfind(b"\n") + 1
                rest = data[cut:]
                if cut:
                    yield data[:cut]
            elif rest and waits < APPEND_WAITS:
                waits += 1
                time.sleep(APPEND_WAIT_S)
            else:
                break
        if rest:
            yield rest + b"\n"

    def _block(self, data: bytes, base: int, needles: Sequence[Needle]) -> None:
        scan, first = self.scan, len(self.scan.owners)
        ends: list[int] = []
        for found in _END.finditer(data):
            scan.owners.append(found[1])
            ends.append(found.end())
        if len(ends) != data.count(b"\n") or not data.isascii():
            del scan.owners[first:]
            ends = [at.end() for at in re.finditer(rb"\n", data)]
            self._parsed_block(data, ends)
        scan.ends.extend(base + end for end in ends)
        low = data.lower()
        for found in _ODD.finditer(low):
            line = bisect_right(ends, found.start()) + first
            scan.odd.setdefault(scan.owners[line], set()).add(line)
        at = low.find(_GONE)
        while at >= 0:
            scan.gone.add(scan.owners[bisect_right(ends, at) + first])
            at = low.find(_GONE, at + 1)
        for wanted, holding in zip(needles, scan.holding, strict=True):
            at = low.find(wanted.text)
            while at >= 0:
                line = bisect_right(ends, at)
                if wanted.stands(low, at):
                    holding.setdefault(scan.owners[line + first], set()).add(line + first)
                    at = low.find(wanted.text, ends[line])
                else:
                    at = low.find(wanted.text, at + 1)

    def _parsed_block(self, data: bytes, ends: list[int]) -> None:
        begin = 0
        for end in ends:
            text = data[begin:end]
            line = self._parsed(text, len(self.scan.owners)) if text.strip() else {}
            record = line.get("record")
            owner = record.encode() if isinstance(record, str) else b""
            if owner:
                self.scan.odd.setdefault(owner, set()).add(len(self.scan.owners))
            self.scan.owners.append(owner)
            begin = end

    def _parsed(self, text: bytes, line: int) -> dict[str, Any]:
        self.lines_parsed += 1
        try:
            found = json.loads(text)
        except ValueError:
            found = None
        if not isinstance(found, dict):
            raise DamagedLogError(f"line {line + 1} of {self.name} cannot be read")
        return found

    def line(self, line: int) -> dict[str, Any]:
        begin = self.scan.ends[line - 1] if line else 0
        self.stream.seek(begin)
        return self._parsed(self.stream.read(self.scan.ends[line] - begin), line)

    def lines_of(self, records: Mapping[str, object]) -> dict[str, list[dict[str, Any]]]:
        wanted = {record.encode(): record for record in records}
        found: dict[str, list[dict[str, Any]]] = {record: [] for record in records}
        for line, owner in enumerate(self.scan.owners):
            if owner in wanted:
                found[wanted[owner]].append(self.line(line))
        return found
