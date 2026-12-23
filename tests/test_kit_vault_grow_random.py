from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_grow import vault_grow, vault_pending, vault_view
from tests.test_kit_vault_view import _ev

RECORDS = ("acme-a1", "acme-b2", "acme-c3", "other-z1")
WRITERS = ("w1", "w2")
KINDS = ("claim", "take", "unassign", "miss", "status", "config", "requeue", "newer", "ended")
PAYLOADS: tuple[Any, ...] = (
    {},
    {"name": "ann"},
    {"to": ["w2", "s1"]},
    {"status": "closed"},
    {"statuses": ["open"]},
    {"events": [{"kind": "claim", "record": "acme-a1"}]},
)
ODD_VALUES: tuple[Any, ...] = (
    *(None, 7, "", "acme-b2", "acme-a1 ", [], ["x"], {"a": 1}, True),
    *(10**400, -1, float("inf"), float("nan")),
)
ESCAPED = bytes([92]) + b"u0061cme-"
SEQUENCES, STEPS = 60, 7


class Lines:
    def __init__(self, seed: int) -> None:
        self.pick = random.Random(seed)
        self.count = 0
        self.line_ids: list[object] = []
        self.event_ids: list[object] = []

    def _body(self, record: str) -> dict[str, Any]:
        value = self.pick.choice(["open", "closed", "blocked", "ann", ""])
        made: tuple[str, dict[str, object]] = self.pick.choice([
            ("status", {"status": value}),
            ("field", {"name": "assignee", "value": value}),
            ("comment", {"text": f'"record": "acme-b2" "id": "{self.count}"'}),
            ("created", {"title": value}),
        ])
        return _ev(record, *made, self.pick.randint(1, 5))

    def _line(self) -> dict[str, Any]:
        record = self.pick.choice(RECORDS)
        self.count += 1
        line: dict[str, Any] = {
            "at": self.count + 0.5,
            "id": f"line-{self.count}",
            "record": record,
            "session": "s1",
            "writer": self.pick.choice(WRITERS),
        }
        if self.pick.random() < 0.6:
            return {**line, "kind": "ledger", "ledger": self._body(record)}
        kind = self.pick.choice(KINDS[:4])
        return {**line, "kind": kind, "payload": self.pick.choice(PAYLOADS)}

    def _changed(self, line: dict[str, Any]) -> dict[str, Any]:
        place = line["ledger"] if "ledger" in line and self.pick.random() < 0.5 else line
        ids = self.line_ids if place is line else self.event_ids
        change = self.pick.randrange(6)
        if change == 0 and ids:
            place["id"] = self.pick.choice(ids)
        elif change == 1:
            del place[self.pick.choice(sorted(place))]
        elif change == 2:
            place[self.pick.choice(sorted(place))] = self.pick.choice(ODD_VALUES)
        elif change == 3:
            place[self.pick.choice(["fold", "note"])] = True
        elif change == 4:
            line["kind"] = self.pick.choice(KINDS)
        else:
            place["record"] = self.pick.choice(RECORDS)
        return line

    def text(self, odd: float) -> bytes:
        line = self._line()
        if self.pick.random() < odd:
            line = self._changed(line)
        self.line_ids.append(line.get("id"))
        if isinstance(line.get("ledger"), dict):
            self.event_ids.append(line["ledger"].get("id"))
        written = json.dumps(line, sort_keys=True).encode()
        if self.pick.random() >= odd:
            return written
        return self.pick.choice([
            json.dumps(line, sort_keys=True, separators=(",", ":")).encode(),
            json.dumps(dict(reversed(line.items()))).encode(),
            written.replace(b"acme-", ESCAPED, 1),
            written.replace(b"acme-", ESCAPED),
            b" " + written,
        ])


def _from_nothing(source: Any) -> tuple[bytes, list[str]]:
    published: dict[str, dict[str, Any]] = {}
    for text in source.raw.splitlines():
        line = json.loads(text)
        published.setdefault(str(line.get("id") or len(published)), line)
    combined, held, unshared = source.projection([*published.values()], source.pending, source.want)
    found = vault_view.carried(combined, source.want)
    shown = vault_view.renumbered(found, held)
    ends = sorted(shown[len(found) :], key=lambda event: event.record)
    texts = [vault_view.events.to_json(event) + "\n" for event in [*shown[: len(found)], *ends]]
    return "".join(texts).encode(), sorted(unshared)


def _outcome(build: Any, *given: Any) -> Any:
    try:
        return build(*given)
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError) as exc:
        return type(exc)


def _seen(built: Any) -> Any:
    return (built.data, sorted(built.unshared)) if isinstance(built, vault_grow.Built) else built


def _moved(pick: random.Random, known: list[bytes], queue: list[bytes]) -> None:
    chance = pick.random()
    if chance < 0.4:
        count = pick.randint(0, len(queue))
        known += queue[:count]
        del queue[:count]
    elif chance < 0.5:
        queue.clear()
    elif chance < 0.55:
        pick.shuffle(queue)
    elif chance < 0.6:
        known.append(pick.choice(known))
    elif chance < 0.65:
        del known[pick.randrange(len(known) - 1)]


@pytest.mark.parametrize("odd", [0.0, 0.03, 0.3])
@pytest.mark.parametrize("every", [False, True], ids=["one project", "all projects"])
def test_random_lines_give_the_same_view_on_the_short_way_and_from_nothing(
    tmp_path: Path, odd: float, every: bool
) -> None:
    want, short = vault_view.Want("acme", all_projects=every), 0
    for seed in range(SEQUENCES):
        lines, folder = Lines(seed), tmp_path / str(seed)
        folder.mkdir()
        state = folder / vault_grow.STATE_NAME
        known: list[bytes] = [lines.text(0) for _ in range(6)]
        queue: list[bytes] = []
        for step in range(STEPS):
            for _ in range(lines.pick.randint(0, 3)):
                (known if lines.pick.random() < 0.4 else queue).append(lines.text(odd))
            _moved(lines.pick, known, queue)
            raw = b"".join(text + b"\n" for text in known)
            waiting = [json.loads(text) for text in queue]
            source = vault_grow.Source(want, "shape", raw, waiting, vault_pending.projection)
            expected = _outcome(_from_nothing, source)
            built = _outcome(vault_grow.whole, source)
            grown = _outcome(vault_grow.grown, folder, str(step - 1), source)
            assert _seen(built) == expected, (seed, step)
            assert grown is None or _seen(grown) == expected, (seed, step)
            short += grown is not None
            state.unlink(missing_ok=True)
            if isinstance(built, type) or not built.plain:
                continue
            (folder / vault_view.events.INITIAL_LOG_NAME).write_bytes(built.data)
            state.write_text(vault_grow.state_of(source, built, str(step)), encoding="utf-8")
    assert short > SEQUENCES * STEPS // 20
