from __future__ import annotations

import json
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests import test_kit_vault_slice as slices
from tests import test_kit_vault_write as base
from tests import vault_write_cases as cases
from tests.test_kit_vault_share import _share, bare
from tests.test_kit_vault_view import _carry, _ev
from tests.vault_write_cases import PROVED, SHORT, WHOLE

__all__ = ["bare"]
commands = cases.commands
vault_write = cases.vault_write
vault_hold = cases.vault_hold
vault_slice = cases.vault_slice
vault_view = vault_slice.vault_view
vault_pending = vault_slice.vault_pending
events = cases.events
CLOSED: dict[str, object] = {"status": "closed"}
_environment = base._environment
_queue = slices._queue


def test_each_write_gives_the_same_answer_on_the_short_and_on_the_whole_read(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = cases.shop(tmp_path, bare)
    cases.holds_every_claim(shop, monkeypatch)
    refused = set()
    for name, call in {**SHORT, **WHOLE}.items():
        short = cases.run(shop, call, monkeypatch, short=True)
        whole = cases.run(shop, call, monkeypatch, short=False)
        assert cases.shown(shop, short) == cases.shown(shop, whole), name
        assert bool(short.said[0]) != bool(short.drafts) or name == "migrate", name
        assert short.cuts == [True] if name in SHORT else not any(short.cuts), name
        assert "vaults" not in short.said[1] + whole.said[1], name
        if short.said[0]:
            refused.add(name)
    assert {
        "update an old read",
        "link in a circle",
        "cancel a parent with a follow-up",
        "close a parent",
        "confirm without a review",
        "create with a held reference",
        "move under its own child",
        "unlink a parent",
        "name the reference of a record: gh-7",
    } <= refused
    assert (
        not {
            "comment",
            "update",
            "link",
            "create",
            "review",
            "cancel",
            "delete",
            "confirm",
            "start",
            "start a child",
            "start a parent",
            "retype",
            "name an outside reference",
            "create with an outside reference",
            "supersede",
            "unlink",
            "move",
            *PROVED,
        }
        & refused
    )


def test_a_write_on_the_short_read_never_builds_the_whole_view(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = cases.shop(tmp_path, bare)

    def refused(*_given: object, **_options: object) -> None:
        raise AssertionError("this write read the whole store")

    monkeypatch.setattr(vault_pending, "present", refused)
    monkeypatch.setattr(vault_write.vault_pending, "present", refused)
    monkeypatch.setattr(vault_view.vault_clone, "valid_events", refused)

    for name in ("comment", "update", "cancel", "link", "create", "create a child", "review"):
        assert SHORT[name](shop), name


def test_a_template_with_an_overseer_check_is_left_to_the_whole_read(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = cases.shop(tmp_path, bare)

    @dataclass(frozen=True)
    class Checked:
        overseer_check: bool = True

    seen = []
    monkeypatch.setattr(vault_hold.vault_config, "applied", lambda *_given: Checked())
    monkeypatch.setattr(vault_write, "view_of", lambda *given: seen.append(given) or 1 / 0)

    with suppress(ZeroDivisionError):
        SHORT["comment"](shop)

    assert len(seen) == 1


@pytest.mark.parametrize("landed", ["waits", "is shared", "is in a new view", "replaced the file"])
def test_a_write_that_lands_before_the_lock_is_seen_by_the_checks(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, landed: str
) -> None:
    shop = cases.shop(tmp_path, bare)
    repo = shop.repo
    ahead = vault_slice.ahead

    def and_another_write(*given: Any) -> bool:
        slices._aged(repo.clone)
        read = ahead(*given)
        _queue(repo.clone, repo.state, _carry([_ev(shop["story"], "tombstone", {}, 9)]))
        if landed != "waits":
            _share(repo.clone, repo.state)
        if landed == "is in a new view":
            folder = vault_slice.vault_lists.folder(repo.clone.folder, "pending", given[1].prefix)
            note = folder / vault_slice.vault_grow.STATE_NAME
            before = note.read_bytes()
            vault_pending.present(repo.clone, given[1], clock=time.time)
            assert note.read_bytes() != before
        if landed == "replaced the file":
            log = repo.clone.folder / vault_view.vault_clone.EVENTS_NAME
            vault_view.vault_clone.durable(log, log.read_text(encoding="utf-8"))
        return read

    monkeypatch.setattr(vault_slice, "ahead", and_another_write)

    with pytest.raises(commands.TrackerCommandError, match="holds no record"):
        SHORT["comment"](shop)


def test_the_answer_shows_a_write_of_another_process_that_landed_after_this_one(
    tmp_path: Path,
    bare: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli = base._load("tracker_cli_vault_slice", "cli.py")
    shop = cases.shop(tmp_path, bare)
    repo, seen = shop.repo, []
    owed, real = cli._owed_of, cli.commands.update

    def updated(*given: Any, **options: Any) -> list:
        written = real(*given, **options)
        _queue(repo.clone, repo.state, _carry([_ev(shop["story"], "status", CLOSED, 9)]))
        return written

    def noting(view: Path, record: str) -> dict[str, object]:
        seen.append(events.fold(events.read_events(view)[0]).records[record].status)
        return owed(view, record)

    monkeypatch.setattr(cli.commands, "update", updated)
    monkeypatch.setattr(cli, "_owed_of", noting)

    assert cli.main(["update", str(repo.ledger), shop["story"], "--field", "priority=1"]) == 0

    assert json.loads(capsys.readouterr().out)["record"] == shop["story"]
    assert seen == ["closed"]
