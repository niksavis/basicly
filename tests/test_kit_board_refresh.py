from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.kit_board_client import Client
from tests.kit_modules import load

KIT_DIR = Path(__file__).parent.parent / ".basicly" / "core" / "kit" / "board"
TRIGGER = "When the vault moves, I want the board to answer at once, so I can keep reading."


server = load(KIT_DIR / "server.py", "basicly_tracker_kit_server")
refresh = server.refresh
cli = server.tracker_cli()


class World:
    def __init__(self, root: Path) -> None:
        self.stamp: tuple = ("head-1",)
        self.now = 0.0
        self.builds: list[Path] = []
        self.fetches = 0
        self.fail = False
        self.logged: list[str] = []
        self.views = refresh.Refresher(
            lambda: self.stamp,
            self.build,
            root,
            fetch=self.fetch,
        )
        self.views.log = self.logged.append
        self.views.clock = lambda: self.now

    def build(self, target: Path) -> dict | None:
        if self.fail:
            return None
        target.mkdir(parents=True)
        self.builds.append(target)
        return {"built": len(self.builds), "stamp": self.stamp}

    def fetch(self) -> None:
        self.fetches += 1


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path / "views")


def test_a_moved_stamp_builds_a_new_view_and_reads_point_at_it(world: World) -> None:
    assert world.views.tick() is True
    first = world.views.current
    assert first is not None and first[1]["built"] == 1

    world.stamp = ("head-2",)
    assert world.views.tick() is True
    assert world.views.current is not None
    assert world.views.current[1] == {"built": 2, "stamp": ("head-2",)}
    assert world.views.current[0] != first[0]


def test_an_unchanged_stamp_builds_nothing_until_the_timer_fetches(world: World) -> None:
    world.views.tick()
    assert world.views.tick() is False
    assert world.fetches == 0

    world.now = world.views.fresh_s
    assert world.views.tick() is False
    assert world.fetches == 1
    assert len(world.builds) == 1


def test_a_fetch_that_moves_the_stamp_rebuilds_the_view(world: World) -> None:
    world.views.tick()
    world.now = world.views.fresh_s

    def moving_fetch() -> None:
        world.stamp = ("head-remote",)

    world.views.fetch = moving_fetch
    assert world.views.tick() is True
    assert world.views.current is not None
    assert world.views.current[1]["stamp"] == ("head-remote",)


def test_a_failed_build_keeps_the_last_view_and_says_so_once(world: World) -> None:
    world.views.tick()
    kept = world.views.current
    world.fail = True
    world.stamp = ("head-2",)

    assert world.views.tick() is False
    assert world.views.tick() is False
    assert world.views.current == kept
    assert world.logged == ["board: the view could not be rebuilt; reads use the last one\n"]


def test_a_write_rebuilds_the_view_even_when_the_stamp_did_not_move(world: World) -> None:
    world.views.tick()
    world.views.refresh_after_write()
    assert world.views.current is not None
    assert world.views.current[1]["built"] == 2


def test_a_write_whose_rebuild_fails_sends_reads_to_the_live_ledger(world: World) -> None:
    world.views.tick()
    world.fail = True
    world.views.refresh_after_write()
    assert world.views.current is None


def test_a_ledger_without_a_vault_never_builds_a_view(world: World) -> None:
    world.stamp = ()
    assert world.views.tick() is False
    world.views.refresh_after_write()
    assert world.builds == []
    assert world.views.current is None


def test_only_the_newest_views_stay_on_disk(world: World) -> None:
    for head in range(4):
        world.stamp = (f"head-{head}",)
        world.views.tick()
    kept = [folder for folder in world.builds if folder.exists()]
    assert kept == world.builds[-world.views.kept_views :]


class Shared:
    def __init__(self, root: Path) -> None:
        self.ledger = root / "repo" / ".basicly" / "ledger"
        self.ledger.mkdir(parents=True)
        vault = root / "vault"
        text = f'vault = "{vault.as_posix()}"\nprefix = "acme"\n'
        (root / "repo" / ".basicly-tracker.toml").write_text(text, encoding="utf-8")
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        subprocess.run(["git", "init", "--bare", "-q", str(vault)], check=True, env=env)
        bare = str(self.clone.bare)
        subprocess.run(["git", "init", "--bare", "-q", bare], check=True, env=env)
        cli.vault_cli.vault_clone.durable(self.clone.folder / "view.tried", "1e18\n")
        self.moves = 0

    @property
    def clone(self) -> Any:
        return cli.vault_cli.view_clone(self.ledger)

    def hold(self, *found: tuple[str, str, dict[str, Any]]) -> None:
        held, events = cli.vault_cli.vault_clone, cli.vault_cli.vault_view.events
        lines = []
        for at, (record, kind, payload) in enumerate(found):
            made = events.event_id_for(record, kind, payload)
            event = events.Event(made, record, at, kind, "t", "2026-01-01T00:00:00Z", payload)
            body = json.loads(events.to_json(event))
            line = {"at": 1.5, "id": f"l{at}", "session": "s", "writer": "w", "record": record}
            lines.append(json.dumps({**line, "kind": "ledger", "ledger": body}, sort_keys=True))
        self.moves += 1
        held.durable(self.clone.folder / held.EVENTS_NAME, "".join(f"{one}\n" for one in lines))
        held.durable(self.clone.folder / held.COVERS_NAME, str(self.moves) * 40 + "\n")


Found = tuple[str, str, dict[str, Any]]
FIRST: Found = ("acme-a1", "created", {"title": "first"})
BAD: Found = ("acme-a1", "note", {"text": 5})
SECOND: Found = ("acme-b2", "created", {"title": "second"})


def _until(done: Callable[[], object]) -> bool:
    end = time.monotonic() + 60
    while not done() and time.monotonic() < end:
        time.sleep(0.02)
    return bool(done())


def test_the_refresh_thread_lives_through_a_bad_vault_line_and_shows_the_repaired_vault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    shared = Shared(tmp_path)
    shared.hold(FIRST)
    made = server.make_server(shared.ledger, "127.0.0.1", 0)
    views, logged = made.views, []
    views.poll_s, views.log = 0.02, logged.append
    try:
        assert views.tick() is True
        views.start()
        shared.hold(FIRST, BAD)
        assert _until(lambda: logged)
        assert views.tick() is False
        shared.hold(FIRST, SECOND)
        assert _until(lambda: any(b"acme-b2" in body for _, body in views.current[1].values()))
        assert views.thread.is_alive()
    finally:
        views.stop()
        made.server_close()


class Recording:
    def __init__(self, ledger: Path) -> None:
        self.current: tuple[Path, dict] | None = None
        self.ledger = ledger
        self.writes = 0

    def refresh_after_write(self) -> None:
        self.writes += 1
        stored = (200, json.dumps({"after_write": self.writes}).encode("utf-8"))
        self.current = (self.ledger, {refresh.read_key("/api/v1/ready", ""): stored})


@pytest.fixture
def seeded(tmp_path: Path) -> tuple[Path, str]:
    directory = tmp_path / "ledger"
    argv = ["create", str(directory), "--prefix", "demo", "--title", "seed"]
    args = cli.arguments.parser().parse_args([
        *argv,
        "--description",
        TRIGGER,
        "--acceptance",
        "- a",
    ])
    code, report = cli.invoke(args)
    assert code == cli.EXIT_OK
    return directory, report["record"]


@pytest.fixture
def ledger(seeded: tuple[Path, str]) -> Path:
    return seeded[0]


@pytest.fixture
def served(ledger: Path) -> Iterator[tuple[Client, Recording]]:
    made = server.make_server(ledger, "127.0.0.1", 0)
    recording = Recording(ledger)
    made.RequestHandlerClass.views = recording
    thread = threading.Thread(target=made.serve_forever, daemon=True)
    thread.start()
    try:
        yield Client(made.server_address[1]), recording
    finally:
        made.shutdown()
        made.server_close()


def test_a_page_read_answers_from_the_stored_view(served: tuple[Client, Recording]) -> None:
    client, recording = served
    stored = (200, json.dumps({"stored": True}).encode("utf-8"))
    recording.current = (recording.ledger, {refresh.read_key("/api/v1/ready", ""): stored})

    assert client.call("GET", "/api/v1/ready") == (200, {"stored": True})
    status, live = client.call("GET", "/api/v1/blocked")
    assert status == 200 and "stored" not in live


def test_a_read_after_a_write_sees_the_view_the_write_rebuilt(
    served: tuple[Client, Recording], seeded: tuple[Path, str]
) -> None:
    client, recording = served
    status, _ = client.call("POST", f"/api/v1/records/{seeded[1]}/comments", {"text": "seen"})
    assert status == 200
    assert recording.writes == 1
    assert client.call("GET", "/api/v1/ready") == (200, {"after_write": 1})


def test_the_listen_queue_holds_a_full_page_load_at_once() -> None:
    assert server.LookupFreeServer.request_queue_size >= len(refresh.PAGE_READS) + 2
