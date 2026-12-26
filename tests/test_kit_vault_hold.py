from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from tests import test_kit_vault_slice as slices
from tests import test_kit_vault_write as base
from tests.test_kit_vault_share import _share, bare
from tests.test_kit_vault_view import _carry, _ev
from tests.tracker_process_fixture import recorded_review, review_payload

__all__ = ["bare"]
commands = base.commands
vault_write = base.vault_write
vault_hold = commands.vault_hold
vault_slice = vault_hold.vault_slice
vault_view = vault_slice.vault_view
vault_pending = vault_slice.vault_pending
events = vault_slice.events
NOW = 1_796_000_000.0
FIXED = vault_write.WriteContext(None, lambda: NOW)
CLOSED: dict[str, object] = {"status": "closed"}
_environment = base._environment
_queue = slices._queue


@dataclass
class Run:
    said: tuple[str, str] = ("", "")
    drafts: list[Any] = field(default_factory=list)
    cuts: list[bool] = field(default_factory=list)


@dataclass(frozen=True)
class Shop:
    repo: Any
    names: dict[str, str]

    def __getitem__(self, name: str) -> str:
        return self.names[name]


CHAIN = ("chain-1", "chain-2", "chain-3", "chain-4", "chain-5")
SHAPED = {
    "description": "When a child is ready, I want it offered, so I can pick it up.",
    "acceptance_criteria": "- the seeded record keeps its criterion",
}


def _shop(tmp_path: Path, bare: Path) -> Shop:
    repo = base._without_vault(base._seeded(tmp_path, bare))
    ledger = repo.ledger
    names = {"story": repo.record, "bare": repo.other}
    for title in (*CHAIN, "parent", "epic", "done", "gone"):
        names[title] = commands.create_root(ledger, {"title": title}, prefix="acme")[0].record
    for title in ("planned", "proved"):
        shaped = {"title": title, **SHAPED}
        names[title] = commands.create_root(ledger, shaped, prefix="acme")[0].record
        recorded_review(commands, ledger, names[title], completed=title == "proved")
    for one, two in pairwise(CHAIN):
        commands.add_dependency(ledger, names[one], names[two], edge_type="blocks")
    task = commands.create_child(ledger, names["epic"], {"title": "task"})[0].record
    commands.create_root(ledger, {"title": "later", "followup_of": task}, prefix="acme")
    names["child"] = commands.create_child(ledger, names["parent"], {"title": "child"})[0].record
    commands.close(ledger, [names["done"]], reason="no need", resolution="cancelled")
    commands.delete(ledger, names["gone"])
    commands.update(ledger, names["bare"], fields={"priority": 3})
    base._with_vault(repo, bare)
    base._hold_the_share_slot(repo)
    vault_write.view_of(vault_write.target_of(ledger, os.environ, time.time), ledger)
    return Shop(repo, names)


def _process(shop: Shop, name: str, *, completed: bool = False, **changed: object) -> list:
    payload = review_payload(("the seeded record keeps its criterion",), 1)
    check = {**payload["checks"][0], **changed}
    if completed:
        check = {**check, "result": check["expected"], "exit_code": 0}
        payload = {"checks": [{key: check[key] for key in check if key != "expected"}]}
    else:
        payload = {**payload, "conversation": [_said(shop, name)], "checks": [check]}
    return commands.record_process(
        shop.repo.ledger, shop[name], payload, completed=completed, redact=FIXED
    )


def _said(shop: Shop, name: str) -> int:
    found = events.read_events(shop.repo.ledger)[0]
    said = [event for event in found if event.kind in events.PROSE_KINDS]
    return max(event.seq for event in said if event.record == shop[name])


def _update(shop: Shop, name: str, **options: Any) -> list:
    return commands.update(shop.repo.ledger, shop[name], context=FIXED, **options)


def _dep(shop: Shop, one: str, two: str, kind: str = "blocks") -> list:
    return commands.add_dependency(
        shop.repo.ledger, shop[one], shop[two], edge_type=kind, context=FIXED
    )


def _comment(shop: Shop, record: str, text: str = "said") -> list:
    return commands.comment(shop.repo.ledger, record, text, context=FIXED)


def _close(shop: Shop, name: str, **options: Any) -> list:
    return commands.close(shop.repo.ledger, [shop[name]], context=FIXED, **options)


def _root(shop: Shop, fields: dict[str, object], **options: Any) -> list:
    return commands.create_root(shop.repo.ledger, fields, prefix="acme", context=FIXED, **options)


def _child(shop: Shop, parent: str, fields: dict[str, object]) -> list:
    return commands.create_child(shop.repo.ledger, parent, fields, context=FIXED)


SHORT: dict[str, Callable[[Shop], object]] = {
    "comment": lambda shop: _comment(shop, shop["story"]),
    "comment on a closed record": lambda shop: _comment(shop, shop["done"]),
    "comment on a deleted record": lambda shop: _comment(shop, shop["gone"]),
    "comment on no record": lambda shop: _comment(shop, "acme-zzzzzzz"),
    "empty comment": lambda shop: _comment(shop, shop["story"], ""),
    "update": lambda shop: _update(shop, "story", fields={"priority": 1}),
    "update to a wrong value": lambda shop: _update(shop, "story", fields={"priority": "high"}),
    "update the holder": lambda shop: _update(shop, "story", fields={"assignee": "bob"}),
    "update nothing": lambda shop: _update(shop, "story"),
    "update an old read": lambda shop: _update(shop, "bare", fields={"priority": 1}, if_seq=0),
    "update labels": lambda shop: _update(shop, "story", add_labels=["area:kit"]),
    "remove a label": lambda shop: _update(shop, "story", remove_labels=["area:none"]),
    "update to blocked": lambda shop: _update(shop, "chain-1", status="blocked"),
    "update to no status": lambda shop: _update(shop, "chain-1", status="later"),
    "update a parent to closed": lambda shop: _update(shop, "parent", status="closed"),
    "close without evidence": lambda shop: _close(shop, "story"),
    "close a parent": lambda shop: _close(shop, "parent", reason="done"),
    "cancel a parent": lambda shop: _close(shop, "parent", reason="no", resolution="cancelled"),
    "cancel": lambda shop: _close(shop, "chain-3", reason="no need", resolution="cancelled"),
    "cancel a parent with a follow-up": lambda shop: _close(
        shop, "epic", reason="no", resolution="cancelled"
    ),
    "close twice": lambda shop: _close(shop, "done", reason="again"),
    "link": lambda shop: _dep(shop, "story", "chain-1"),
    "link to itself": lambda shop: _dep(shop, "story", "story"),
    "link again": lambda shop: _dep(shop, "chain-1", "chain-2"),
    "link in a circle": lambda shop: _dep(shop, "chain-5", "chain-1"),
    "link to a deleted record": lambda shop: _dep(shop, "story", "gone"),
    "link to a second parent": lambda shop: _dep(shop, "child", "story", "parent-child"),
    "link under its own child": lambda shop: _dep(shop, "parent", "child", "parent-child"),
    "link of no known type": lambda shop: _dep(shop, "story", "chain-1", "likes"),
    "create": lambda shop: _root(shop, {"title": "new"}),
    "create with a holder": lambda shop: _root(shop, {"title": "new", "assignee": "bob"}),
    "create with a wrong value": lambda shop: _root(shop, {"title": "new", "priority": "high"}),
    "create a child": lambda shop: _child(shop, shop["parent"], {"title": "second"}),
    "create a child of no record": lambda shop: _child(shop, "acme-zzzzzzz", {"title": "x"}),
    "create a child of a deleted record": lambda shop: _child(shop, shop["gone"], {"title": "x"}),
    "review": lambda shop: _process(shop, "story"),
    "review of another criterion": lambda shop: _process(shop, "story", criterion="another"),
    "review without a command": lambda shop: _process(shop, "story", command=[]),
    "confirm without a review": lambda shop: _process(shop, "story", completed=True),
    "confirm": lambda shop: _process(shop, "planned", completed=True),
    "confirm another command": lambda shop: _process(
        shop, "planned", completed=True, command=["other"]
    ),
    "close a planned record": lambda shop: _close(shop, "planned", reason="done"),
    "close a proved record": lambda shop: _close(shop, "proved", reason="done"),
    "mark ready": lambda shop: commands.mark_ready(
        shop.repo.ledger, shop["story"], "ann", context=FIXED
    ),
}
WHOLE: dict[str, Callable[[Shop], object]] = {
    "start": lambda shop: _update(shop, "story", status="in_progress"),
    "retype": lambda shop: _update(shop, "story", fields={"issue_type": "bug"}),
    "name an outside reference": lambda shop: _update(
        shop, "story", fields={"external_ref": "gh-1"}
    ),
    "create with an outside reference": lambda shop: _root(
        shop, {"title": "new", "external_ref": "gh-1"}
    ),
    "supersede": lambda shop: commands.close_with(
        shop.repo.ledger,
        [shop["chain-3"]],
        ending=commands.closing.Ending(
            reason="moved", resolution="cancelled", superseded_by=shop["story"]
        ),
        context=FIXED,
    ),
    "unlink": lambda shop: commands.remove_dependency(
        shop.repo.ledger, shop["chain-1"], shop["chain-2"], context=FIXED
    ),
    "move": lambda shop: commands.reparent(
        shop.repo.ledger, shop["child"], shop["story"], context=FIXED
    ),
    "delete": lambda shop: commands.delete(shop.repo.ledger, shop["bare"], context=FIXED),
    "migrate": lambda shop: commands.migrate_fields(shop.repo.ledger, context=FIXED),
}


def _run(
    shop: Shop, call: Callable[[Shop], object], patch: pytest.MonkeyPatch, *, short: bool
) -> Run:
    run, cut = Run(), vault_slice.cut
    vault_slice._PROVED.key = ("", "", 0)

    def cutting(*given: Any) -> bool:
        run.cuts.append(cut(*given))
        return run.cuts[-1] and short

    def written(_clone: Any, lines: list[Any], **_options: object) -> dict[str, object]:
        run.drafts += [line["ledger"] for line in lines]
        return {}

    with patch.context() as local:
        local.setattr(vault_slice, "cut", cutting)
        local.setattr(vault_write.vault_queue, "write", written)
        local.setattr(vault_write.vault_hooks, "due_share", lambda *_given, **_options: None)
        try:
            call(shop)
        except (ValueError, commands.TrackerCommandError, events.LedgerError) as exc:
            run.said = type(exc).__name__, str(exc)
    return run


def _shown(shop: Shop, run: Run) -> tuple[tuple[str, str], list[Any]]:
    known = set(shop.names.values())
    said = run.said[0], re.sub(r"acme-[a-z0-9]{4}(?= (cannot set|or)|`)", "acme-new", run.said[1])
    drafts = []
    for line in run.drafts:
        new = line["record"] not in known
        text = json.dumps(line, sort_keys=True)
        found = json.loads(text.replace(line["record"], "acme-new") if new else text)
        drafts.append({**found, "id": ""} if new else found)
    return said, drafts


def test_each_write_gives_the_same_answer_on_the_short_and_on_the_whole_read(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = _shop(tmp_path, bare)
    refused = set()
    for name, call in {**SHORT, **WHOLE}.items():
        short = _run(shop, call, monkeypatch, short=True)
        whole = _run(shop, call, monkeypatch, short=False)
        assert _shown(shop, short) == _shown(shop, whole), name
        assert bool(short.said[0]) != bool(short.drafts) or name == "migrate", name
        assert short.cuts == ([True] if name in SHORT else []), name
        assert "vaults" not in short.said[1] + whole.said[1], name
        if short.said[0]:
            refused.add(name)
    assert {
        "update an old read",
        "link in a circle",
        "cancel a parent with a follow-up",
        "close a parent",
        "confirm without a review",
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
            *PROVED,
        }
        & refused
    )


def test_a_write_on_the_short_read_never_builds_the_whole_view(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = _shop(tmp_path, bare)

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
    shop = _shop(tmp_path, bare)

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
    shop = _shop(tmp_path, bare)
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
    shop = _shop(tmp_path, bare)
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


PROVED = {"close a proved record"}
