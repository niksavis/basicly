from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tests import test_kit_vault_write as base
from tests.tracker_process_fixture import recorded_review, review_payload

if TYPE_CHECKING:
    import pytest

commands = base.commands
vault_write = base.vault_write
vault_hold = commands.vault_hold
vault_slice = vault_hold.vault_slice
events = vault_slice.events
NOW = 1_796_000_000.0
FIXED = vault_write.WriteContext(None, lambda: NOW)
_RECORD = re.compile(r"acme-[a-z0-9]{4,}(\.\d+)?")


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


def shop(tmp_path: Path, bare: Path) -> Shop:
    repo = base._without_vault(base._seeded(tmp_path, bare))
    ledger = repo.ledger
    names = {"story": repo.record, "bare": repo.other}
    for title in (*CHAIN, "parent", "epic", "done", "gone"):
        names[title] = commands.create_root(ledger, {"title": title}, prefix="acme")[0].record
    kind = "parent-child"
    for title in ("planned", "proved", "ready parent", "ready child"):
        shaped = {"title": title, **SHAPED}
        names[title] = commands.create_root(ledger, shaped, prefix="acme")[0].record
        if title == "ready child":
            commands.add_dependency(ledger, names[title], names["ready parent"], edge_type=kind)
        recorded_review(commands, ledger, names[title], completed=title == "proved")
    for one, two in pairwise(CHAIN):
        commands.add_dependency(ledger, names[one], names[two], edge_type="blocks")
    task = commands.create_child(ledger, names["epic"], {"title": "task"})[0].record
    commands.create_root(ledger, {"title": "later", "followup_of": task}, prefix="acme")
    names["child"] = commands.create_child(ledger, names["parent"], {"title": "child"})[0].record
    for title, ref in (("bare", "gh-7"), ("done", "gh-8"), ("gone", "gh-9")):
        commands.update(ledger, names[title], fields={"external_ref": ref})
    for title, parent in (("free", "parent"), ("leaf", "free")):
        names[title] = commands.create_root(ledger, {"title": title}, prefix="acme")[0].record
        commands.add_dependency(ledger, names[title], names[parent], edge_type=kind)
    commands.close(ledger, [names["done"]], reason="no need", resolution="cancelled")
    commands.delete(ledger, names["gone"])
    commands.update(ledger, names["bare"], fields={"priority": 3})
    base._with_vault(repo, bare)
    base._hold_the_share_slot(repo)
    vault_write.view_of(vault_write.target_of(ledger, os.environ, time.time), ledger)
    return Shop(repo, names)


def holds_every_claim(shop: Shop, patch: pytest.MonkeyPatch) -> None:
    target = vault_write.target_of(shop.repo.ledger, os.environ, time.time)
    mine = vault_write.vault_queue.writer_of(target.state), target.session
    patch.setattr(vault_write.vault_claim, "holder", lambda *_given: mine)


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


def _named(shop: Shop, ref: str) -> list:
    return _update(shop, "story", fields={"external_ref": ref})


def _supersede(shop: Shop, name: str, by: str) -> list:
    ending = commands.closing.Ending(reason="moved", resolution="cancelled", superseded_by=by)
    return commands.close_with(shop.repo.ledger, [shop[name]], ending=ending, context=FIXED)


def _unlink(shop: Shop, one: str, two: str, kind: str = "blocks") -> list:
    return commands.remove_dependency(
        shop.repo.ledger, shop[one], shop[two], edge_type=kind, context=FIXED
    )


def _move(shop: Shop, name: str, parent: str) -> list:
    return commands.reparent(shop.repo.ledger, shop[name], shop[parent], context=FIXED)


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
    "start": lambda shop: _update(shop, "planned", status="in_progress"),
    "start without a review": lambda shop: _update(shop, "story", status="in_progress"),
    "retype": lambda shop: _update(shop, "story", fields={"issue_type": "bug"}),
    "name an outside reference": lambda shop: _update(
        shop, "story", fields={"external_ref": "gh-1"}
    ),
    "create with an outside reference": lambda shop: _root(
        shop, {"title": "new", "external_ref": "gh-1"}
    ),
    "supersede": lambda shop: _supersede(shop, "chain-3", shop["story"]),
    "unlink": lambda shop: _unlink(shop, "chain-1", "chain-2"),
    "move": lambda shop: _move(shop, "free", "story"),
    "delete": lambda shop: commands.delete(shop.repo.ledger, shop["bare"], context=FIXED),
    "start a child": lambda shop: _update(shop, "ready child", status="in_progress"),
    "start a closed record": lambda shop: _update(shop, "done", status="in_progress"),
    "start with a blocker": lambda shop: _update(shop, "chain-1", status="in_progress"),
    "start under an outside reference": lambda shop: _update(
        shop, "planned", status="in_progress", fields={"external_ref": "worktree:lane:harness/lane"}
    ),
    "retype to no type": lambda shop: _update(shop, "story", fields={"issue_type": "thing"}),
    "retype a parent": lambda shop: _update(shop, "epic", fields={"issue_type": "bug"}),
    "retype a child": lambda shop: _update(shop, "child", fields={"issue_type": "epic"}),
    **{
        f"name the reference of a record: {ref or 'none'}": partial(_named, ref=ref)
        for ref in ("gh-7", "gh-8", "gh-9", "gh-77", "")
    },
    "create with a held reference": lambda shop: _root(
        shop, {"title": "new", "external_ref": "gh-7"}
    ),
    "create a child with a held reference": lambda shop: _child(
        shop, shop["parent"], {"title": "new", "external_ref": "gh-7"}
    ),
    "supersede by a deleted record": lambda shop: _supersede(shop, "chain-3", shop["gone"]),
    "supersede by itself": lambda shop: _supersede(shop, "chain-3", shop["chain-3"]),
    "supersede by no record": lambda shop: _supersede(shop, "chain-3", "acme-zzzzzzz"),
    "supersede by a name": lambda shop: _supersede(shop, "chain-3", "the other one"),
    "supersede a parent": lambda shop: _supersede(shop, "parent", shop["story"]),
    "unlink no link": lambda shop: _unlink(shop, "chain-1", "chain-3"),
    "unlink a parent": lambda shop: _unlink(shop, "child", "parent", "parent-child"),
    "move to its own parent": lambda shop: _move(shop, "free", "parent"),
    "move under its own child": lambda shop: _move(shop, "free", "leaf"),
    "move a dotted child": lambda shop: _move(shop, "child", "story"),
    "move a record without a parent": lambda shop: _move(shop, "story", "epic"),
    "move to a deleted record": lambda shop: _move(shop, "free", "gone"),
    "delete a parent": lambda shop: commands.delete(
        shop.repo.ledger, shop["parent"], context=FIXED
    ),
    "delete twice": lambda shop: commands.delete(shop.repo.ledger, shop["gone"], context=FIXED),
}
WHOLE: dict[str, Callable[[Shop], object]] = {
    "start a parent": lambda shop: _update(shop, "ready parent", status="in_progress"),
    "start a parent without a review": lambda shop: _update(shop, "parent", status="in_progress"),
    "name an odd reference": partial(_named, ref='the "first" one'),
    "create started": lambda shop: _root(shop, {"title": "new"}, status="in_progress"),
    "migrate": lambda shop: commands.migrate_fields(shop.repo.ledger, context=FIXED),
}


def run(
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


def shown(shop: Shop, run: Run) -> tuple[tuple[str, str], list[Any]]:
    known = set(shop.names.values())
    said = (
        run.said[0],
        _RECORD.sub(lambda found: found[0] if found[0] in known else "acme-new", run.said[1]),
    )
    drafts = []
    for line in run.drafts:
        new = line["record"] not in known
        text = json.dumps(line, sort_keys=True)
        found = json.loads(text.replace(line["record"], "acme-new") if new else text)
        drafts.append({**found, "id": ""} if new else found)
    return said, drafts


PROVED = {"close a proved record"}
