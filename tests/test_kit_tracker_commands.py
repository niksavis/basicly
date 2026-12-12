from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.tracker_process_fixture import recorded_review

REPO_ROOT = Path(__file__).parent.parent
KIT_DIR = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


commands = _load(KIT_DIR / "commands.py", "tracker_commands")
queries = commands.queries
events = commands.events

SHAPED = {
    "description": "When a child is ready, I want it offered, so I can pick it up.",
    "acceptance_criteria": "- the ready query offers it",
    "requirements": "- standard library only",
}


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    directory = tmp_path / "ledger"
    commands.create_root(directory, {"title": "root"}, prefix="acme")
    return directory


def root_of(ledger: Path) -> str:
    (record,) = [key for key in queries.folded(ledger) if "." not in key]
    return record


def labels(ledger: Path, record: str) -> tuple:
    return commands.labels_of(queries.folded(ledger)[record].fields.get("labels"))


def test_a_field_write_lands_under_the_name_it_was_given(ledger: Path) -> None:
    record = root_of(ledger)

    commands.update(ledger, record, fields={"priority": 1})

    assert queries.folded(ledger)[record].fields["priority"] == 1


def test_add_label_accumulates_against_the_set_the_record_already_holds(ledger: Path) -> None:
    record = root_of(ledger)

    commands.update(ledger, record, add_labels=["cut-a"])
    commands.update(ledger, record, add_labels=["cut-b"])

    assert labels(ledger, record) == ("cut-a", "cut-b")


def test_remove_label_drops_one_and_leaves_the_rest(ledger: Path) -> None:
    record = root_of(ledger)
    commands.update(ledger, record, add_labels=["cut-a,cut-b,cut-c"])

    commands.update(ledger, record, remove_labels=["cut-b"])

    assert labels(ledger, record) == ("cut-a", "cut-c")


def test_a_repeated_add_does_not_duplicate_the_label(ledger: Path) -> None:
    record = root_of(ledger)

    commands.update(ledger, record, add_labels=["cut-a"])
    commands.update(ledger, record, add_labels=["cut-a"])

    assert labels(ledger, record) == ("cut-a",)


def test_an_update_asking_for_no_change_is_refused(ledger: Path) -> None:
    with pytest.raises(events.LedgerError, match="no change"):
        commands.update(ledger, root_of(ledger))


def test_a_write_against_an_absent_record_is_refused(ledger: Path) -> None:
    with pytest.raises(events.LedgerError, match="holds no record"):
        commands.update(ledger, "acme-nope", status="open")


def test_a_child_nests_under_its_parent_and_carries_the_edge(ledger: Path) -> None:
    record = root_of(ledger)

    child = commands.create_child(ledger, record, {"title": "a child"})[0].record

    assert child.startswith(record + ".")
    views, children = queries.views_and_children(ledger)
    assert children[record] == [child]
    assert [edge.target for edge in views[child].dependencies] == [record]


def test_a_decomposed_parent_leaves_the_ready_set_and_its_child_enters_it(ledger: Path) -> None:
    record = root_of(ledger)
    child = commands.create_child(ledger, record, {"title": "a child", **SHAPED})[0].record

    recorded_review(commands, ledger, child)

    assert [row["record"] for row in queries.ready(ledger)["records"]] == [child]
    assert [row["record"] for row in queries.blocked(ledger)["records"]] == [record]


def test_a_blocked_row_carries_the_title_a_client_draws(ledger: Path) -> None:
    record = root_of(ledger)
    commands.create_child(ledger, record, {"title": "a child"})

    (row,) = queries.blocked(ledger)["records"]

    assert row["title"] == queries.folded(ledger)[record].fields["title"]
    assert row["title"]


def test_a_blocking_edge_holds_the_dependent_until_the_blocker_closes(ledger: Path) -> None:
    record = root_of(ledger)
    first = commands.create_child(ledger, record, {"title": "first", **SHAPED})[0].record
    second = commands.create_child(ledger, record, {"title": "second", **SHAPED})[0].record
    recorded_review(commands, ledger, first, completed=True)

    commands.add_dependency(ledger, second, first, edge_type="blocks")

    assert [row["record"] for row in queries.ready(ledger)["records"]] == [first]

    commands.close(ledger, [first], reason="landed")
    recorded_review(commands, ledger, second)

    assert [row["record"] for row in queries.ready(ledger)["records"]] == [second]


def test_an_edge_into_a_record_the_ledger_does_not_hold_is_refused(ledger: Path) -> None:
    with pytest.raises(events.LedgerError, match="holds no record"):
        commands.add_dependency(ledger, root_of(ledger), "acme-nope", edge_type="blocks")


def test_an_edge_that_closes_a_cycle_is_refused(ledger: Path) -> None:
    record = root_of(ledger)
    first = commands.create_child(ledger, record, {"title": "first"})[0].record
    second = commands.create_child(ledger, record, {"title": "second"})[0].record
    commands.add_dependency(ledger, second, first, edge_type="blocks")

    with pytest.raises(events.LedgerError, match="closes a cycle"):
        commands.add_dependency(ledger, first, second, edge_type="blocks")


def test_an_edge_the_record_already_has_is_refused_by_name(ledger: Path) -> None:
    record = root_of(ledger)
    first = commands.create_child(ledger, record, {"title": "first"})[0].record
    second = commands.create_child(ledger, record, {"title": "second"})[0].record
    commands.add_dependency(ledger, second, first, edge_type="blocks")

    with pytest.raises(events.LedgerError, match=f"{second} already has a blocks edge on {first}"):
        commands.add_dependency(ledger, second, first, edge_type="blocks")


def test_an_edge_type_the_tracker_does_not_know_is_refused_with_the_known_types(
    ledger: Path,
) -> None:
    record = root_of(ledger)
    child = commands.create_child(ledger, record, {"title": "a child"})[0].record

    with pytest.raises(events.LedgerError, match="'blcks' is not an edge type; use one of blocks"):
        commands.add_dependency(ledger, child, record, edge_type="blcks")


def test_waiting_on_a_closed_record_is_refused_and_related_is_kept(ledger: Path) -> None:
    record = root_of(ledger)
    done = commands.create_child(ledger, record, {"title": "done"})[0].record
    other = commands.create_child(ledger, record, {"title": "other"})[0].record
    commands.update(ledger, done, fields=SHAPED)
    recorded_review(commands, ledger, done, completed=True)

    commands.close(ledger, [done], reason="shipped")

    with pytest.raises(events.LedgerError, match=f"{done} is closed"):
        commands.add_dependency(ledger, other, done, edge_type="blocks")
    commands.add_dependency(ledger, other, done, edge_type="related")

    views, _ = queries.views_and_children(ledger)
    assert ("related", done) in {(edge.type, edge.target) for edge in views[other].dependencies}


def test_a_crossing_of_two_edge_types_is_not_a_cycle(ledger: Path) -> None:

    record = root_of(ledger)
    child = commands.create_child(ledger, record, {"title": "a child"})[0].record

    commands.add_dependency(ledger, record, child, edge_type="blocks")

    assert queries.blocked(ledger)["count"] >= 1


def test_a_blocker_the_ledger_does_not_hold_reads_as_unknown_not_as_satisfied(
    ledger: Path,
) -> None:

    record = root_of(ledger)
    events.append(
        ledger,
        [
            events.Draft(
                record,
                commands.events.KIND_EDGE,
                {
                    commands.ledger_keys.EDGE_FROM: record,
                    commands.ledger_keys.EDGE_TO: "acme-gone",
                    commands.ledger_keys.EDGE_TYPE: "blocks",
                },
            )
        ],
    )

    (row,) = queries.blocked(ledger)["records"]
    assert row["blocked_by"] == [{"record": "acme-gone", "status": "unknown"}]


def test_a_comment_is_appended_in_order(ledger: Path) -> None:
    record = root_of(ledger)

    commands.comment(ledger, record, "first")
    commands.comment(ledger, record, "second")

    assert queries.folded(ledger)[record].comments == ["first", "second"]


def test_prose_is_written_as_a_note_and_never_as_a_comment(ledger: Path) -> None:

    record = root_of(ledger)

    commands.comment(ledger, record, "written today")

    written = [event for event in events.read_events(ledger)[0] if event.payload.get("text")]
    assert [event.kind for event in written] == [events.KIND_NOTE]
    assert queries.folded(ledger)[record].comments == ["written today"]


def test_an_empty_comment_is_refused(ledger: Path) -> None:
    with pytest.raises(events.LedgerError, match="needs a body"):
        commands.comment(ledger, root_of(ledger), "")


def test_a_close_records_the_reason_beside_the_status(ledger: Path) -> None:
    record = root_of(ledger)

    commands.update(ledger, record, fields=SHAPED)
    recorded_review(commands, ledger, record, completed=True)

    commands.close(ledger, [record], reason="shipped")

    state = queries.folded(ledger)[record]
    assert state.status == "closed"
    assert state.fields["close_reason"] == "shipped"


def test_a_delete_leaves_every_view_and_never_yields_its_id_again(ledger: Path) -> None:
    record = root_of(ledger)
    child = commands.create_child(ledger, record, {"title": "a child"})[0].record

    commands.delete(ledger, child)

    assert queries.folded(ledger)[child].tombstoned
    assert queries.query_records(ledger) == [
        held for held in queries.query_records(ledger) if held["record"] != child
    ]
    assert commands.create_child(ledger, record, {"title": "next"})[0].record != child


def test_a_write_against_a_tombstoned_record_is_refused(ledger: Path) -> None:
    record = root_of(ledger)
    child = commands.create_child(ledger, record, {"title": "a child"})[0].record
    commands.delete(ledger, child)

    with pytest.raises(events.LedgerError, match="holds no record"):
        commands.update(ledger, child, status="open")


def test_stats_counts_by_status_and_leaves_the_tombstoned_out_of_the_total(
    ledger: Path,
) -> None:
    record = root_of(ledger)
    first = commands.create_child(ledger, record, {"title": "first"})[0].record
    second = commands.create_child(ledger, record, {"title": "second"})[0].record
    commands.update(ledger, first, fields=SHAPED)
    recorded_review(commands, ledger, first, completed=True)

    commands.close(ledger, [first], reason="landed")
    commands.delete(ledger, second)

    report = commands.queries.stats(ledger)

    assert report["records"] == 2
    assert report["tombstoned"] == 1
    assert report["by_status"] == {"closed": 1, "open": 1}


def test_a_directory_that_is_not_a_ledger_is_refused_by_a_query(tmp_path: Path) -> None:
    with pytest.raises(events.LedgerError, match="not a ledger directory"):
        queries.stats(tmp_path / "nowhere")


def test_an_update_over_a_field_changed_since_the_reader_saw_it_is_refused(ledger: Path) -> None:
    record = root_of(ledger)
    seen = queries.folded(ledger)[record].max_seq
    commands.update(ledger, record, fields={"description": "written by the CLI"})

    with pytest.raises(events.LedgerError, match=f"{record} changed description after you read"):
        commands.update(ledger, record, fields={"description": "written in the page"}, if_seq=seen)

    assert queries.folded(ledger)[record].fields["description"] == "written by the CLI"


def test_an_update_after_a_comment_or_another_field_changed_still_lands(ledger: Path) -> None:
    record = root_of(ledger)
    seen = queries.folded(ledger)[record].max_seq
    commands.comment(ledger, record, "a comment in between")
    commands.update(ledger, record, fields={"title": "renamed by the CLI"})

    commands.update(ledger, record, fields={"description": "written in the page"}, if_seq=seen)

    folded = queries.folded(ledger)[record]
    assert (folded.fields["title"], folded.fields["description"]) == (
        "renamed by the CLI",
        "written in the page",
    )


def test_undep_retracts_an_edge_and_the_dependent_is_ready_again(ledger: Path) -> None:
    record = root_of(ledger)
    first = commands.create_child(ledger, record, {"title": "first", **SHAPED})[0].record
    second = commands.create_child(ledger, record, {"title": "second", **SHAPED})[0].record
    recorded_review(commands, ledger, first)

    commands.add_dependency(ledger, second, first, edge_type="blocks")

    commands.remove_dependency(ledger, second, first, edge_type="blocks")
    recorded_review(commands, ledger, second)

    assert second in [row["record"] for row in queries.ready(ledger)["records"]]
    listed = {row["record"]: row["dependencies"] for row in queries.query_records(ledger)}
    assert listed[second] == [{"id": record, "dependency_type": "parent-child"}]


def test_dep_after_undep_of_the_same_edge_holds_the_edge_again(ledger: Path) -> None:
    record = root_of(ledger)
    first = commands.create_child(ledger, record, {"title": "first"})[0].record
    second = commands.create_child(ledger, record, {"title": "second"})[0].record

    commands.add_dependency(ledger, second, first, edge_type="blocks")
    commands.remove_dependency(ledger, second, first, edge_type="blocks")
    again = commands.add_dependency(ledger, second, first, edge_type="blocks")
    assert again
    assert (first, "blocks") in _edges(ledger, second)

    commands.remove_dependency(ledger, second, first, edge_type="blocks")
    assert (first, "blocks") not in _edges(ledger, second)


def _edges(ledger: Path, record: str) -> set[tuple[str, str]]:
    listed = {row["record"]: row["dependencies"] for row in queries.query_records(ledger)}
    return {(edge["id"], edge["dependency_type"]) for edge in listed[record]}


def test_undep_of_an_edge_the_record_does_not_hold_is_refused(ledger: Path) -> None:
    record = root_of(ledger)
    child = commands.create_child(ledger, record, {"title": "a child"})[0].record

    with pytest.raises(events.LedgerError, match="nothing to retract"):
        commands.remove_dependency(ledger, child, record, edge_type="blocks")
    with pytest.raises(events.LedgerError, match="not retractable"):
        commands.remove_dependency(ledger, child, record, edge_type="parent-child")


def _kit_cli(cwd: Path, *argv: str) -> tuple[int, dict]:
    done = subprocess.run(  # nosec B603
        [sys.executable, str(KIT_DIR / "cli.py"), *argv],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode, json.loads(done.stdout)


def test_redirect_routes_worktree_reads_and_writes_to_the_shared_ledger(tmp_path: Path) -> None:
    base_ledger = tmp_path / "base" / ".basicly" / "ledger"
    commands.create_root(base_ledger, {"title": "root"}, prefix="acme")
    record = root_of(base_ledger)
    lane = tmp_path / "lane"
    lane_ledger = lane / ".basicly" / "ledger"
    shutil.copytree(base_ledger, lane_ledger)
    (lane / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    (lane_ledger / "redirect").write_text(f"{tmp_path / 'base'}\n", encoding="utf-8")
    before = {one.name: one.read_bytes() for one in lane_ledger.iterdir()}

    wrote, _ = _kit_cli(lane, "comment", ".basicly/ledger", record, "from the lane")
    commands.comment(base_ledger, record, "from the base")
    read, shown = _kit_cli(lane, "show", ".basicly/ledger", record)

    assert (wrote, read) == (0, 0)
    assert queries.folded(base_ledger)[record].comments == ["from the lane", "from the base"]
    assert shown["comments"] == ["from the lane", "from the base"]
    assert {one.name: one.read_bytes() for one in lane_ledger.iterdir()} == before
