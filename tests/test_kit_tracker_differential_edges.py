from __future__ import annotations

import collections
from pathlib import Path
from typing import Any

import pytest

from basicly import tracker
from tests.committed_ledger import committed_ledger

REPO_ROOT = Path(__file__).resolve().parent.parent
PARENT = "edge-1"
CHILD = "edge-1.1"
PARENT_CHILD = "parent-child"


def _kit(root: Path = REPO_ROOT) -> Any:
    return tracker.kit(root)


def _one_relation_stated_twice(ledger: Path, root: Path) -> Any:

    kit = _kit(root)
    events, ledger_keys = kit.events, kit.ledger_keys
    relation = {
        ledger_keys.EDGE_FROM: CHILD,
        ledger_keys.EDGE_TO: PARENT,
        ledger_keys.EDGE_TYPE: PARENT_CHILD,
    }
    events.append(
        ledger,
        [
            events.Draft(PARENT, "created", {"title": "the epic"}),
            events.Draft(CHILD, "created", {"title": "the child"}),
            events.Draft(CHILD, events.KIND_EDGE, dict(relation)),
            events.Draft(
                CHILD,
                events.KIND_EDGE,
                {
                    **relation,
                    ledger_keys.ASSERTED_AT_KEY: "2026-08-16T15:27:37.836780869Z",
                    ledger_keys.ASSERTED_BY_KEY: "an-importer",
                },
            ),
        ],
    )
    return kit


def test_two_events_stating_one_relation_fold_to_one_edge(tmp_path: Path, work_repo: Path) -> None:

    kit = _one_relation_stated_twice(tmp_path, work_repo)
    collected = kit.read_ledger(tmp_path)

    stated = [event for event in collected if event.kind == kit.events.KIND_EDGE]
    views = kit.views_from_events(collected)

    assert len(stated) == 2
    assert views[CHILD].dependencies == (kit.Edge(target=PARENT, type=PARENT_CHILD),)


def test_the_surviving_edge_carries_the_stronger_provenance_label(
    tmp_path: Path, work_repo: Path
) -> None:

    kit = _kit(work_repo)
    events, provenance = kit.events, kit.provenance
    key = provenance.EdgeKey(source=CHILD, edge_type=PARENT_CHILD, target=PARENT)
    events.append(
        tmp_path,
        [
            provenance.edge_draft(key, provenance.INFERRED, detail="scope globs overlap"),
            provenance.edge_draft(key, provenance.EXTRACTED, detail="the owner said so"),
        ],
    )
    collected = kit.read_ledger(tmp_path)

    edge_fold = provenance.fold_edges(collected)

    assert list(edge_fold.edges) == [key]
    assert edge_fold.edges[key].label == provenance.EXTRACTED
    assert [item.label for item in edge_fold.edges[key].history] == [
        provenance.INFERRED,
        provenance.EXTRACTED,
    ]
    assert len(kit.views_from_events(collected)[CHILD].dependencies) == 1


@pytest.mark.live_ledger
def test_the_committed_ledger_folds_every_stated_relation_to_one_row() -> None:

    kit = _kit()
    labels = kit.provenance.labels
    collected = kit.read_ledger(committed_ledger(REPO_ROOT))
    edge_kinds = (kit.events.KIND_EDGE, kit.events.KIND_EDGE_RETRACTED)

    stated: collections.Counter[tuple[str, object, object]] = collections.Counter()
    for event in collected:
        if event.kind in edge_kinds:
            payload = event.payload
            keys = labels.DIALECT_KEYS[kit.provenance.edge_dialect(payload)]
            stated[(event.record, payload.get(keys[1]), payload.get(keys[0]))] += 1
    twice = [relation for relation, count in stated.items() if count > 1]

    assert twice, "no relation in the committed ledger is stated twice; the subject is gone"

    inflated = []
    for record, view in kit.views_from_events(collected).items():
        rows = [edge for edge in view.dependencies if edge.type == PARENT_CHILD]
        if len(rows) != len({edge.target for edge in rows}):
            inflated.append((record, len(rows), len({edge.target for edge in rows})))

    assert inflated == []


def test_a_line_that_is_not_an_event_is_refused_by_file_line_and_fsck(
    tmp_path: Path, work_repo: Path
) -> None:
    kit = _one_relation_stated_twice(tmp_path, work_repo)
    log = next(tmp_path.glob("*.jsonl"))
    lines = log.read_text(encoding="utf-8").splitlines(keepends=True)
    log.write_text("".join([lines[0], "<<<<<<< HEAD\n", *lines[1:]]), encoding="utf-8")

    with pytest.raises(ValueError, match="fsck") as refused:
        kit.read_ledger(tmp_path)

    assert str(refused.value) == _unreadable(log.name, f"fsck {tmp_path.as_posix()}")


def _unreadable(log: str, command: str) -> str:
    return (
        f"the ledger holds 1 line(s) that are not events ({log}:2), so its records cannot be "
        f"read whole; run `{command}` to see each line, then restore the file from git or "
        "remove the merge-conflict lines"
    )


def test_an_unreadable_ledger_names_the_configured_vault_in_its_fsck_command(
    tmp_path: Path, work_repo: Path
) -> None:
    ledger = tmp_path / "ledger"
    kit = _one_relation_stated_twice(ledger, work_repo)
    log = next(ledger.glob("*.jsonl"))
    lines = log.read_text(encoding="utf-8").splitlines(keepends=True)
    log.write_text("".join([lines[0], "<<<<<<< HEAD\n", *lines[1:]]), encoding="utf-8")
    url = "https://example.com/team/backlog-vault"
    (tmp_path / ".basicly-tracker.toml").write_text(
        f'vault = "{url}"\nprefix = "acme"\n', encoding="utf-8"
    )

    with pytest.raises(ValueError, match="fsck") as refused:
        kit.read_ledger(ledger)

    assert str(refused.value) == _unreadable(log.name, f"fsck --vault {url}")
