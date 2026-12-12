from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

KIT_DIR = Path(__file__).parent.parent / ".basicly" / "core" / "kit" / "tracker"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


commands = _load(KIT_DIR / "commands.py", "tracker_commands_reparent")
queries = commands.queries
events = commands.events
differential = queries.differential


def _root(ledger: Path, title: str, kind: str = "") -> str:
    fields = {"title": title, **({"issue_type": kind} if kind else {})}
    return commands.create_root(ledger, fields, prefix="acme")[0].record


def _parents(ledger: Path, record: str) -> list[str]:
    listed = {row["record"]: row["dependencies"] for row in queries.query_records(ledger)}
    return [edge["id"] for edge in listed[record] if edge["dependency_type"] == "parent-child"]


def _children(ledger: Path, parent: str) -> set[str]:
    views = differential.views_from_events(events.read_events(ledger)[0])
    return set(differential.children_of(views, differential.DEFAULT_VOCABULARY).get(parent, ()))


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    return tmp_path / "ledger"


def test_reparent_moves_a_record_so_every_reader_sees_only_the_new_parent(ledger: Path) -> None:
    old, new, record = _root(ledger, "old"), _root(ledger, "new"), _root(ledger, "moved")
    commands.add_dependency(ledger, record, old, edge_type="parent-child")

    commands.reparent(ledger, record, new)

    assert _parents(ledger, record) == [new]
    assert record in _children(ledger, new)
    assert record not in _children(ledger, old)


def test_a_move_there_and_back_ends_under_the_first_parent(ledger: Path) -> None:
    old, new, record = _root(ledger, "old"), _root(ledger, "new"), _root(ledger, "moved")
    commands.add_dependency(ledger, record, old, edge_type="parent-child")

    commands.reparent(ledger, record, new)
    commands.reparent(ledger, record, old)

    assert _parents(ledger, record) == [old]
    assert record not in _children(ledger, new)


def test_reparent_refuses_a_record_whose_dotted_id_spells_its_parent(ledger: Path) -> None:
    old, new = _root(ledger, "old"), _root(ledger, "new")
    child = commands.create_child(ledger, old, {"title": "a child"})[0].record
    before = events.read_events(ledger)[0]

    with pytest.raises(events.LedgerError, match="dotted id spells that parent"):
        commands.reparent(ledger, child, new)

    assert events.read_events(ledger)[0] == before
    assert _parents(ledger, child) == [old]


def test_reparent_refuses_a_record_with_no_parent_and_names_dep(ledger: Path) -> None:
    record, new = _root(ledger, "alone"), _root(ledger, "new")

    with pytest.raises(events.LedgerError, match="has no parent to move from"):
        commands.reparent(ledger, record, new)


def test_reparent_refuses_a_parent_the_record_type_may_not_sit_under(ledger: Path) -> None:
    epic, other = _root(ledger, "epic", "epic"), _root(ledger, "a task", "task")
    record = _root(ledger, "moved", "task")
    commands.add_dependency(ledger, record, epic, edge_type="parent-child")
    before = events.read_events(ledger)[0]

    with pytest.raises(events.LedgerError, match="holds no task"):
        commands.reparent(ledger, record, other)

    assert events.read_events(ledger)[0] == before
    assert _parents(ledger, record) == [epic]


def test_reparent_moves_a_record_with_two_parents_to_the_one_new_parent(ledger: Path) -> None:
    first, second, new = _root(ledger, "first"), _root(ledger, "second"), _root(ledger, "new")
    record = _root(ledger, "moved")
    commands.add_dependency(ledger, record, first, edge_type="parent-child")
    commands.add_dependency(ledger, record, second, edge_type="parent-child")

    commands.reparent(ledger, record, new)

    assert _parents(ledger, record) == [new]


def test_undep_still_refuses_a_parent_link_and_names_reparent(ledger: Path) -> None:
    old, record = _root(ledger, "old"), _root(ledger, "moved")
    commands.add_dependency(ledger, record, old, edge_type="parent-child")

    with pytest.raises(events.LedgerError, match="move it with reparent"):
        commands.remove_dependency(ledger, record, old, edge_type="parent-child")
