from __future__ import annotations

import json
import random
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from tests.test_kit_vault_checked import vault_clone, vault_record

if TYPE_CHECKING:
    import pytest

shapes = vault_clone.vault_shapes
WAIT_S = 20.0
MORE = 200
LOST_BEFORE = (
    "fsrsssfrsrsrsrrsrsffrrssrr",
    "fffsrffsfsrffsfrrrrrsfsfsf",
    "srsrrffffrfffsfrssrrsfsssr",
    "frrffsffsrfrrrfsrfsrrrsrfs",
    "fffffsffsrrrrsrrrfsssfrrfs",
    "ssrsssrffssrrrssfrrfrffrsr",
    "sssfsrfrssrrrrfsrfrfsrfrsf",
    "fssffsrsrsrsfssfsrrrrfffrf",
)
LINE = b'{"id": "a"}\n'


class _Worker:
    def __init__(self, name: str, work: Callable[[], None]) -> None:
        self.go, self.paused = threading.Semaphore(0), threading.Semaphore(0)
        self.ended, self.error = False, None
        self.thread = threading.Thread(target=self._run, args=(work,), name=name, daemon=True)
        self.thread.start()

    def _run(self, work: Callable[[], None]) -> None:
        assert self.go.acquire(timeout=WAIT_S)
        try:
            work()
        except (AssertionError, OSError, ValueError) as exc:
            self.error = exc
        self.ended = True
        self.paused.release()

    def pause(self) -> None:
        self.paused.release()
        assert self.go.acquire(timeout=WAIT_S)

    def step(self) -> None:
        self.go.release()
        assert self.paused.acquire(timeout=WAIT_S)


def _claim(clone: Any, lines: int) -> None:
    stored = vault_record._stored(clone)
    file, raw = vault_record._raw(clone)
    raw += LINE * lines
    digest = vault_record.hashlib.sha256(raw).hexdigest()
    rules = vault_record._rules()
    part = vault_record._Part(len(raw), raw.count(b"\n"), digest, len(raw), rules)
    vault_record._keep(clone, part, stored, file)


def _rebuild(clone: Any) -> None:
    events = clone.folder / vault_clone.EVENTS_NAME
    shapes.forget_checks(clone.folder)
    fresh = events.with_suffix(".new")
    fresh.write_bytes(LINE)
    fresh.replace(events)
    shapes.start_checks(clone.folder, LINE, vault_clone.events._publish_text)


def _orders() -> Iterator[str]:
    yield from LOST_BEFORE
    chance = random.Random(1)
    for _ in range(MORE):
        yield "".join(chance.choices("rfs", k=26))


def _run(folder: Path, order: str) -> list[Path]:
    clone = SimpleNamespace(folder=folder, url="vault")
    for path in folder.iterdir():
        path.unlink()
    (folder / vault_clone.EVENTS_NAME).write_bytes(LINE)
    shapes.start_checks(folder, LINE, vault_clone.events._publish_text)
    works = {
        "r": lambda: _rebuild(clone),
        "f": lambda: _claim(clone, 1),
        "s": lambda: _claim(clone, 1),
    }
    workers = {name: _Worker(name, work) for name, work in works.items()}
    _WORKERS.update({worker.thread: worker for worker in workers.values()})
    for name in order + "r" * 26 + "f" * 26 + "s" * 26:
        if not workers[name].ended:
            workers[name].step()
    _WORKERS.clear()
    assert [worker.error for worker in workers.values()] == [None] * 3
    return shapes.checks(folder)


_WORKERS: dict[threading.Thread, _Worker] = {}


def _pausing(real: Callable[..., Any]) -> Callable[..., Any]:
    def call(*args: Any, **named: Any) -> Any:
        worker = _WORKERS.get(threading.current_thread())
        if worker is not None:
            worker.pause()
        return real(*args, **named)

    return call


def test_a_result_is_left_after_each_order_of_a_rebuild_and_two_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for owner, name in (
        (vault_record, "_stored"),
        (vault_record, "_file"),
        (vault_clone.events, "_publish_text"),
        (shapes, "checks"),
        (Path, "replace"),
        (Path, "unlink"),
    ):
        monkeypatch.setattr(owner, name, _pausing(getattr(owner, name)))

    lost = []
    for order in _orders():
        left = _run(tmp_path, order)
        if not left or not all(json.loads(path.read_text())["size"] for path in left):
            lost.append(order)

    assert lost == []
