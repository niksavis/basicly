from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from tests.kit_deployment_helpers import (
    CLOCK,
    KIT_RELATIVE,
    REPO_ROOT,
    _load,
    events,
    fsck,
    snapshot,
)

cli = _load(REPO_ROOT / KIT_RELATIVE / "cli.py", "kit_shards_test_cli")

WRITER = "lane-one"
OTHER = "lane-two"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@t")
    _git(root, "config", "user.name", "t")
    (root / "seed").write_text("seed\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "seed")
    return root


def _append(ledger: Path, record: str, *, writer: str | None = None) -> None:
    events.append(
        ledger,
        [events.Draft(record, events.KIND_CREATED, {"title": f"record {record}"})],
        actor="test",
        clock=lambda: CLOCK,
        writer=writer,
    )


def _records(ledger: Path) -> set[str]:
    found, quarantined = events.read_events(ledger)
    assert quarantined == []
    return set(events.fold(found).records)


def test_a_directory_outside_a_repository_keeps_the_single_trunk_log(tmp_path: Path) -> None:
    _append(tmp_path, "demo-a")

    assert events.pending_paths(tmp_path) == []
    assert [path.name for path in events.log_paths(tmp_path)] == [events.INITIAL_LOG_NAME]


def test_an_existing_single_log_ledger_folds_unchanged_once_shards_appear(repo: Path) -> None:
    ledger = repo / "ledger"
    ledger.mkdir()
    _append(ledger, "demo-trunk", writer="")
    trunk_only = _records(ledger)

    _append(ledger, "demo-shard")

    assert trunk_only == {"demo-trunk"}
    assert _records(ledger) == {"demo-trunk", "demo-shard"}
    assert (ledger / events.INITIAL_LOG_NAME).exists()


def test_the_writer_is_the_branch_so_two_branches_append_to_two_files(repo: Path) -> None:
    ledger = repo / "ledger"
    ledger.mkdir()

    _git(repo, "checkout", "-qb", "feature/one")
    _append(ledger, "demo-one")
    _git(repo, "checkout", "-qb", "feature/two", "main")
    _append(ledger, "demo-two")

    names = [path.name for path in events.pending_paths(ledger)]
    assert len(names) == 2
    assert names[0].startswith("pending-feature-one-")
    assert names[1].startswith("pending-feature-two-")


@pytest.mark.parametrize(
    "pair",
    [
        ("feat/a", "feat-a"),
        ("feat/a", "feat.a"),
        ("x" * 64 + "-one", "x" * 64 + "-two"),
    ],
    ids=["slash-and-hyphen", "slash-and-dot", "same-first-64"],
)
def test_two_branches_whose_names_clean_alike_append_to_two_files(
    repo: Path, pair: tuple[str, str]
) -> None:
    ledger = repo / "ledger"
    ledger.mkdir()

    for branch in pair:
        _git(repo, "checkout", "-qb", branch, "main")
        _append(ledger, f"demo-{len(events.pending_paths(ledger))}")

    names = [path.name for path in events.pending_paths(ledger)]
    assert len(names) == 2
    assert all(events.WRITER_PATTERN.match(events.writer_of(name)) for name in names)


def test_a_detached_head_is_named_rather_than_falling_back_to_the_trunk(repo: Path) -> None:
    ledger = repo / "ledger"
    ledger.mkdir()
    head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    _git(repo, "checkout", "-q", head)

    _append(ledger, "demo-detached")

    writer = events.derive_writer(ledger)
    assert writer is not None
    assert writer.startswith(f"{events.DETACHED_WRITER}-")
    assert (ledger / f"pending-{writer}.jsonl").exists()


def test_a_branch_named_like_a_hashed_name_gets_its_own_file(repo: Path) -> None:
    ledger = repo / "ledger"
    ledger.mkdir()
    _git(repo, "checkout", "-qb", "feat/a", "main")
    _append(ledger, "demo-slash")
    hashed = events.writer_of(events.pending_paths(ledger)[0])
    _git(repo, "checkout", "-qb", hashed, "main")
    _append(ledger, "demo-lookalike")

    names = [path.name for path in events.pending_paths(ledger)]

    assert hashed.startswith("feat-a-")
    assert len(names) == 2


def test_a_long_branch_name_keeps_a_64_character_writer_with_a_16_hex_digest(
    repo: Path,
) -> None:
    ledger = repo / "ledger"
    ledger.mkdir()
    stem = "release/" + "a" * 39
    for branch in (stem + "x" * 30, stem + "y" * 30):
        _git(repo, "checkout", "-qb", branch, "main")
        _append(ledger, f"demo-{len(events.pending_paths(ledger))}")

    writers = [events.writer_of(path) for path in events.pending_paths(ledger)]

    assert len(set(writers)) == 2
    assert all(len(writer) == 64 for writer in writers)
    assert all(events.WRITER_PATTERN.match(writer) for writer in writers)
    assert all(re.fullmatch(r"[0-9a-f]{16}", writer[-16:]) for writer in writers)
    assert writers[0][:47] == writers[1][:47]


def test_two_detached_worktrees_append_to_two_files(repo: Path, tmp_path: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    folders = [tmp_path / "one", tmp_path / "two"]
    for folder in folders:
        _git(repo, "worktree", "add", "-q", "--detach", str(folder), head)

    writers = {events.derive_writer(folder) for folder in folders}

    assert len(writers) == 2
    assert all(str(writer).startswith(f"{events.DETACHED_WRITER}-") for writer in writers)


def test_a_linked_worktree_writes_under_its_own_branch(repo: Path, tmp_path: Path) -> None:
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", "-b", "lane", str(linked))
    ledger = linked / "ledger"
    ledger.mkdir()

    _append(ledger, "demo-lane")

    assert [path.name for path in events.pending_paths(ledger)] == ["pending-lane.jsonl"]


def _merged_children(repo: Path, tmp_path: Path) -> tuple[Path, str, list[str]]:
    parent = "demo-ab12"
    _append(repo / "ledger", parent)
    (repo / ".gitattributes").write_text("pending-*.jsonl -text merge=union\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "parent")
    made = []
    for lane in (WRITER, OTHER):
        copy = tmp_path / lane
        _git(repo, "worktree", "add", "-q", "-b", lane, str(copy))
        fields = {"title": f"child of {lane}"}
        made.append(cli.commands.create_child(copy / "ledger", parent, fields)[0].record)
        _git(copy, "add", "-A")
        _git(copy, "commit", "-qm", lane)
    for lane in (WRITER, OTHER):
        _git(repo, "merge", "-q", "--no-edit", lane)
    return repo / "ledger", parent, made


def test_children_of_two_branches_are_both_found_in_order_under_their_parent(
    repo: Path, tmp_path: Path
) -> None:
    ledger, parent, made = _merged_children(repo, tmp_path)

    rows = [str(row["record"]) for row in cli.commands.queries.query_records(ledger)]
    shown = cli.record_view.read_record(ledger, parent)

    assert len(set(made)) == 2
    assert rows == [parent, *sorted(made)]
    assert {row["id"] for row in shown["dependents"]} == set(made)


def test_two_children_that_got_one_id_are_named_with_both_titles(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli.commands.ids, "next_child_id", lambda parent, _minted: f"{parent}.7")
    ledger, _parent, (record, _same) = _merged_children(repo, tmp_path)
    titles = [f"child of {WRITER}", f"child of {OTHER}"]

    found = [one for one in fsck.check(ledger).findings if one.kind == fsck.CONFLICTING_FORK]
    shown = cli.record_view.read_record(ledger, record)

    assert [one.subject for one in found] == [record]
    assert all(title in found[0].detail for title in titles)
    assert [one["values"] for one in shown["conflicts"]] == [sorted(titles)]

    cli.commands.update(ledger, record, fields={"title": titles[0]})
    assert cli.record_view.read_record(ledger, record)["conflicts"] == []


def test_a_writer_naming_a_path_is_refused_rather_than_escaping_the_ledger(tmp_path: Path) -> None:
    with pytest.raises(events.LedgerError, match="must match"):
        events.pending_path(tmp_path, "../escape")


def test_compaction_moves_every_shard_into_the_trunk_and_unlinks_it(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    _append(tmp_path, "demo-one", writer=WRITER)
    _append(tmp_path, "demo-two", writer=OTHER)

    done = snapshot.compact(tmp_path)

    assert done.appended == 2
    assert done.duplicates == 0
    assert events.pending_paths(tmp_path) == []
    assert _records(tmp_path) == {"demo-trunk", "demo-one", "demo-two"}


def test_compaction_names_one_writer_and_leaves_the_others(tmp_path: Path) -> None:
    _append(tmp_path, "demo-one", writer=WRITER)
    _append(tmp_path, "demo-two", writer=OTHER)

    snapshot.compact(tmp_path, writers=(WRITER,))

    assert [path.name for path in events.pending_paths(tmp_path)] == [f"pending-{OTHER}.jsonl"]


def test_compacting_the_same_events_twice_appends_them_once(tmp_path: Path) -> None:
    _append(tmp_path, "demo-one", writer=WRITER)
    shard = events.pending_path(tmp_path, WRITER)
    carried = shard.read_text(encoding="utf-8")
    snapshot.compact(tmp_path)
    shard.write_text(carried, encoding="utf-8")

    second = snapshot.compact(tmp_path)

    assert second.appended == 0
    assert second.duplicates == 1
    assert _records(tmp_path) == {"demo-one"}
    trunk = events.append_target(tmp_path, writer="")
    assert len(trunk.read_text(encoding="utf-8").splitlines()) == 1


def test_compaction_is_a_no_op_on_a_ledger_holding_no_shard(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")

    done = snapshot.compact(tmp_path)

    assert done.shards == ()
    assert done.appended == 0


@pytest.mark.parametrize("key,value", [("actor", "different"), ("seq", 8), ("seq", True)])
def test_compaction_preserves_conflicting_copies_and_every_shard(
    tmp_path: Path, key: str, value: str | int
) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    _append(tmp_path, "demo-one", writer=WRITER)
    trunk = events.append_target(tmp_path, writer="")
    conflicting = json.loads(trunk.read_text(encoding="utf-8"))
    conflicting[key] = value
    shard = events.pending_path(tmp_path, OTHER)
    shard.write_text(json.dumps(conflicting) + "\n", encoding="utf-8")
    before = {one: one.read_bytes() for one in tmp_path.glob("*.jsonl")}

    with pytest.raises(events.LedgerError, match=r"different.*content"):
        snapshot.compact(tmp_path)

    assert {one: one.read_bytes() for one in before} == before


def test_compaction_removes_identical_trunk_copies_without_changing_surviving_bytes(
    tmp_path: Path,
) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    trunk = events.append_target(tmp_path, writer="")
    original = trunk.read_bytes().replace(b"\n", b"\r\n")
    trunk.write_bytes(original + original)
    before = events.fold(events.read_events(tmp_path)[0]).records

    compacted = snapshot.compact(tmp_path)

    assert compacted.duplicates == 1
    assert trunk.read_bytes() == original
    assert events.fold(events.read_events(tmp_path)[0]).records == before


def test_a_pending_conflict_prevents_planned_trunk_deduplication(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    trunk = events.append_target(tmp_path, writer="")
    original = trunk.read_bytes()
    trunk.write_bytes(original + original)
    conflicting = json.loads(original)
    conflicting["actor"] = "different"
    shard = events.pending_path(tmp_path, WRITER)
    shard.write_text(json.dumps(conflicting) + "\n", encoding="utf-8")
    before = {one: one.read_bytes() for one in (trunk, shard)}

    with pytest.raises(events.LedgerError, match="different stored content"):
        snapshot.compact(tmp_path)

    assert {one: one.read_bytes() for one in before} == before


def test_compaction_keeps_distinct_generations_of_the_same_logical_payload(tmp_path: Path) -> None:
    payload = {"text": "repeated fact"}
    events.append(
        tmp_path,
        [
            events.Draft("demo-a", "created", {"title": "record"}),
            events.Draft("demo-a", "comment", payload),
            events.Draft("demo-a", "comment", payload, generation=2),
        ],
        writer=WRITER,
    )

    compacted = snapshot.compact(tmp_path)

    assert compacted.duplicates == 0
    held = events.canonical_order(events.read_events(tmp_path)[0])
    assert len(held) == 3
    assert [one.payload for one in held if one.kind == "comment"] == [payload, payload]


def test_rotation_refuses_while_a_shard_holds_uncompacted_events(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    _append(tmp_path, "demo-one", writer=WRITER)

    with pytest.raises(snapshot.SnapshotError, match="compact before rotating"):
        snapshot.rotate(tmp_path, "2027")


def test_rotation_proceeds_once_the_shard_is_compacted(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    _append(tmp_path, "demo-one", writer=WRITER)
    snapshot.compact(tmp_path)

    rotation = snapshot.rotate(tmp_path, "2027")

    assert rotation.log.name == "events-2027.jsonl"
    assert _records(tmp_path) == {"demo-trunk", "demo-one"}


def test_a_shard_makes_the_derived_snapshot_stale(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    snapshot.rebuild(tmp_path)
    assert not snapshot.staleness(tmp_path).stale

    _append(tmp_path, "demo-one", writer=WRITER)

    assert snapshot.staleness(tmp_path).stale


def test_fsck_is_reachable_from_the_one_command_a_consumer_knows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _append(tmp_path, "demo-trunk", writer="")

    assert cli.main(["fsck", str(tmp_path)]) == cli.EXIT_OK

    report = json.loads(capsys.readouterr().out)
    assert report["clean"] is True
    assert report["records"] == 1


def test_fsck_rebuild_writes_the_derivatives_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    snapshot.rebuild(tmp_path)
    assert snapshot.snapshot_path(tmp_path).is_file(), "the control: a derivative exists"

    assert cli.main(["fsck", str(tmp_path), "--rebuild"]) == cli.EXIT_OK

    report = json.loads(capsys.readouterr().out)
    assert report["rebuilt"], "a rebuild names what it wrote"
    assert snapshot.snapshot_path(tmp_path).is_file()


def test_the_shard_gate_stays_quiet_at_the_warn_threshold(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    for index in range(fsck.SHARDS_WARN_ABOVE):
        events.pending_path(tmp_path, f"w{index:05d}").write_text("", encoding="utf-8")

    report = fsck.check(tmp_path)

    assert [found for found in report.findings if found.kind == fsck.SHARD_BACKLOG] == []


def test_the_shard_gate_warns_one_past_the_warn_threshold(tmp_path: Path) -> None:
    _append(tmp_path, "demo-trunk", writer="")
    for index in range(fsck.SHARDS_WARN_ABOVE + 1):
        events.pending_path(tmp_path, f"w{index:05d}").write_text("", encoding="utf-8")

    found = [one for one in fsck.check(tmp_path).findings if one.kind == fsck.SHARD_BACKLOG]

    assert len(found) == 1
    assert found[0].severity == fsck.WARNING


def test_the_shard_gate_refuses_one_past_the_refuse_threshold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fsck, "SHARDS_WARN_ABOVE", 2)
    monkeypatch.setattr(fsck, "SHARDS_REFUSE_ABOVE", 4)
    _append(tmp_path, "demo-trunk", writer="")
    for index in range(5):
        events.pending_path(tmp_path, f"w{index:05d}").write_text("", encoding="utf-8")

    report = fsck.check(tmp_path)
    found = [one for one in report.findings if one.kind == fsck.SHARD_BACKLOG]

    assert len(found) == 1
    assert found[0].severity == fsck.BROKEN
    assert not report.clean
