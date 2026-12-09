from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import time
from pathlib import Path

import pytest

from tests.test_orch_pace import (
    FIVE_RESET,
    NOW,
    PACKAGE,
    FakeLedger,
    log,
    record,
    snapshot,
    state_store,
    tracker,
    window,
    write_snapshot,
)

costs = importlib.import_module("orch_pace.costs")
commands = importlib.import_module("orch_pace.commands")
pace_notes = importlib.import_module("orch_pace.pace_notes")
share = importlib.import_module("orch_pace.share")
kit_note = importlib.import_module("orch_state.note")


class FakeList:
    def __init__(self, records: list[dict[str, object]]) -> None:
        self.records = records
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str]) -> str:
        self.calls.append(argv[2:])
        assert argv[2:4] == ["list", argv[3]]
        mark = argv[-1]
        return json.dumps({"records": [r for r in self.records if mark in json.dumps(r)]})


def stored(tmp_path: Path, records: list[dict[str, object]]) -> dict[str, str]:
    base = tmp_path / "store"
    base.mkdir(parents=True, exist_ok=True)
    pace_notes.imported(base / pace_notes.NAME, list(records))
    return {"ORCH_STATE_ROOT": str(base)}


def done_note(change: str, kind: str, by: str = " by=landing") -> str:
    return f"[pace done] five_hour=50.0 resets_at={FIVE_RESET} change={change} type={kind}{by}"


def test_orch_pace_sums_the_newest_cost_of_each_record_per_type(tmp_path: Path) -> None:
    records = [
        {"record": "a-1", "comments": [done_note("9.0", "task"), done_note("4.0", "task")]},
        {
            "record": "a-2",
            "comments": [{"text": done_note("6.0", "task", " working_sessions=3 by=claim")}],
        },
        {"record": "a-3", "comments": [done_note("unknown_crossed_reset", "bug")]},
        {"record": "a-4", "comments": [done_note("2.5", "bug", " by=manual")]},
        {"record": "a-5", "comments": [done_note("0.0", "task", "")]},
    ]
    shown = costs.lines(tmp_path, stored(tmp_path, records))
    assert shown == [
        "cost per record type (five_hour percent per delivered record):",
        costs.HEADER,
        f"{'bug':<12} {2:>7} {'2.5':>7} {'2.5':>6} {1:>13}",
        f"{'task':<12} {2:>7} {'5.0':>7} {'6.0':>6} {0:>13}",
    ]
    assert costs.lines(tmp_path / "empty", stored(tmp_path / "empty", [])) == [
        "cost per record type: no [pace done] note with by= yet"
    ]


FAKE_CLI = """import json, sys
from pathlib import Path
log = Path(sys.argv[0]).with_name("calls.jsonl")
if sys.argv[1] == "fail":
    raise SystemExit(1)
if sys.argv[1] == "comment":
    with log.open("a", encoding="utf-8") as out:
        out.write(json.dumps(sys.argv[1:]) + "\\n")
    print("{}")
else:
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    notes = [{"text": json.loads(line)[-1]} for line in lines]
    print(json.dumps({"comment_log": notes, "fields": {"issue_type": "task"}}))
"""


def vault_repo(tmp_path: Path, used: float, vault: bool = True) -> tuple[Path, dict[str, str]]:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    if vault:
        (repo / ".basicly-tracker.toml").write_text("", encoding="utf-8")
    cli = repo / record.TRACKER_CLI
    cli.parent.mkdir(parents=True)
    cli.write_text(FAKE_CLI, encoding="utf-8")
    now = int(time.time())
    write_snapshot(tmp_path / "snaps" / "statusline.json", window(used, [[now, used]], now + 3600))
    (tmp_path / "store").mkdir()
    env = {
        snapshot.DIR_ENV: str(tmp_path / "snaps"),
        "ORCH_STATE_ROOT": str(tmp_path / "store"),
        "ORCH_SESSION_ID": "s1",
    }
    return repo, env


def comments(repo: Path) -> list[str]:
    log_file = repo / record.TRACKER_CLI.with_name("calls.jsonl")
    if not log_file.exists():
        return []
    return [json.loads(line)[-1] for line in log_file.read_text(encoding="utf-8").splitlines()]


def test_the_claim_and_the_landing_keep_the_usage_off_the_tracker(tmp_path: Path) -> None:
    repo, env = vault_repo(tmp_path, 20.0)
    assert kit_note.pace(repo, env, "acme-1", "start")
    write_snapshot(
        tmp_path / "snaps" / "statusline.json",
        window(27.5, [[int(time.time()), 27.5]], int(time.time()) + 3600),
    )
    assert kit_note.pace(repo, env, "acme-1", "done")
    assert comments(repo) == []
    noted = pace_notes.texts(tmp_path / "store" / pace_notes.NAME, "acme-1")
    assert noted[0].startswith("[pace start] five_hour=20.0 ")
    assert noted[0].endswith(" working_sessions=0 by=claim")
    assert " change=7.5 type=task " in noted[1]
    assert noted[1].endswith(" by=landing")


@pytest.mark.parametrize("case", ["ledger-mode", "stale", "tracker-fails", "no-store"])
def test_a_pace_note_that_cannot_be_written_is_skipped_without_an_error(
    tmp_path: Path, case: str, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, env = vault_repo(tmp_path, 20.0, vault=case != "ledger-mode")
    if case == "stale":
        old = int(time.time()) - 900
        write_snapshot(
            tmp_path / "snaps" / "statusline.json", window(20.0, [[old, 20.0]], old + 3600)
        )
    if case == "tracker-fails":
        assert kit_note.pace(repo, env, "acme-1", "start")
        (repo / record.TRACKER_CLI).write_text("raise SystemExit(1)\n", encoding="utf-8")
    if case == "no-store":
        del env["ORCH_STATE_ROOT"]
    moment = "done" if case == "tracker-fails" else "start"
    assert kit_note.pace(repo, env, "acme-1", moment) is False
    assert comments(repo) == []
    named = "pace note for acme-1 not kept: no orch state folder; set ORCH_STATE_ROOT"
    assert (named in capsys.readouterr().err) is (case == "no-store")


def test_a_landed_vault_claim_asks_for_the_start_pace_note(monkeypatch: pytest.MonkeyPatch) -> None:
    kit = PACKAGE.parent / "tracker" / "vault_cli.py"
    spec = importlib.util.spec_from_file_location("basicly_tracker_kit_vault_cli_pace", kit)
    assert spec is not None
    assert spec.loader is not None
    vault_cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vault_cli)
    seen: list[tuple[str, dict[str, object]]] = []
    landed = {"exit": vault_cli.vault_claim.LANDED}
    monkeypatch.setattr(vault_cli, "_clone", lambda _args: Path("clone"))
    monkeypatch.setattr(vault_cli, "_state", lambda _args: Path("state"))
    monkeypatch.setattr(vault_cli.vault_claim, "claim", lambda *_a, **_k: landed)
    monkeypatch.setattr(
        vault_cli.vault_orch, "call", lambda name, _environ, **fields: seen.append((name, fields))
    )
    args = argparse.Namespace(record="acme-5", session="s1", deadline=30.0, vault="v", state=None)
    shown = vault_cli._claim_vault(args, vault_cli.vault_write.WriteContext(None, time.time))
    assert shown["exit"] == vault_cli.vault_claim.LANDED
    assert set(shown["timing"]) == {"note_s", "pace_s"}
    assert [name for name, _fields in seen] == ["note", "pace"]
    assert seen[0][1] == {"item": "acme-5", "last": "claimed acme-5"}
    assert {key: seen[1][1][key] for key in ("record", "moment")} == {
        "record": "acme-5",
        "moment": "start",
    }
    assert callable(seen[1][1]["comment"])


def overseer_rules(tmp_path: Path, cap: str) -> Path:
    root = tmp_path / ".orchestrator"
    root.mkdir()
    rules = tmp_path / ".basicly-local" / "overseer" / "rules.md"
    rules.parent.mkdir(parents=True)
    rules.write_text(f"---\nfive_hour_share: {cap}\ncadence: 2h\n---\n", encoding="utf-8")
    return root


def test_orch_pace_shows_the_overseer_share_of_this_window(tmp_path: Path) -> None:
    old = FIVE_RESET - 5 * 3600
    records = [
        {
            "record": "o-1",
            "fields": {"labels": "overseer,harness"},
            "comments": [done_note("4.0", "task")],
        },
        {
            "record": "o-2",
            "fields": {"labels": ["overseer"]},
            "comments": [done_note("3.5", "bug")],
        },
        {
            "record": "o-3",
            "fields": {"labels": "overseer"},
            "comments": [done_note("9.0", "task").replace(str(FIVE_RESET), str(old))],
        },
        {"record": "a-1", "fields": {"labels": "harness"}, "comments": [done_note("8.0", "task")]},
    ]
    root = overseer_rules(tmp_path, "10")

    shown = share.line(tmp_path, FIVE_RESET, root, stored(tmp_path / "a", records))

    assert shown == "overseer share: 7.5 of 10 five_hour points this window, within (o-1, o-2)"
    records[3]["fields"] = {"labels": "overseer"}
    over = share.line(tmp_path, FIVE_RESET, root, stored(tmp_path / "b", records))
    assert "15.5 of 10" in over
    assert "the Overseer starts no new record" in over


def test_orch_pace_reads_the_local_notes_once_for_the_share_and_the_costs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []
    real = pace_notes.entries

    def counted(path: object) -> list[object]:
        calls.append(path)
        return real(path)

    monkeypatch.setattr(pace_notes, "entries", counted)
    fetch = costs.once(tmp_path, stored(tmp_path, []))
    root = overseer_rules(tmp_path, "10")

    share.line(tmp_path, FIVE_RESET, root, None, fetch)
    costs.lines(tmp_path, None, fetch)

    assert len(calls) == 1


def test_orch_pace_names_a_missing_overseer_share(tmp_path: Path) -> None:
    root = overseer_rules(tmp_path, "none")

    shown = share.line(tmp_path, FIVE_RESET, root, stored(tmp_path, []))

    assert (
        shown
        == "overseer share: no five_hour_share in .basicly-local/overseer/rules.md front matter"
    )


def test_the_import_copies_old_tracker_notes_once_and_writes_nothing_to_the_tracker(
    tmp_path: Path,
) -> None:
    old = [
        {
            "record": "o-1",
            "fields": {"labels": ["overseer"]},
            "comments": [done_note("4.0", "task")],
        },
        {
            "record": "a-1",
            "comments": [
                {"text": f"[pace start] five_hour=40.0 resets_at={FIVE_RESET} by=claim"},
                {"text": "an ordinary comment"},
            ],
        },
    ]
    listing = FakeList(old)
    env = stored(tmp_path, [])
    found = tracker(tmp_path, listing)

    first = commands.import_notes(tmp_path, env, found)
    second = commands.import_notes(tmp_path, env, found)

    assert first.startswith("imported 2 pace note(s)")
    assert second.startswith("imported 0 pace note(s)")
    assert all(call[0] == "list" for call in listing.calls)
    notes = tmp_path / "store" / pace_notes.NAME
    assert pace_notes.texts(notes, "a-1") == [
        f"[pace start] five_hour=40.0 resets_at={FIVE_RESET} by=claim"
    ]
    assert "o-1" in share.line(tmp_path, FIVE_RESET, overseer_rules(tmp_path, "10"), env)


def local_env(tmp_path: Path) -> dict[str, str]:
    (tmp_path / "store").mkdir(exist_ok=True)
    return {snapshot.DIR_ENV: str(tmp_path), state_store.ROOT_ENV: str(tmp_path / "store")}


def kept(tmp_path: Path, name: str) -> list[str]:
    return pace_notes.texts(tmp_path / "store" / pace_notes.NAME, name)


def test_orch_pace_note_keeps_the_percent_change_on_this_machine(tmp_path: Path) -> None:
    target = tmp_path / "statusline.json"
    env = local_env(tmp_path)
    ledger = FakeLedger()
    found = tracker(tmp_path, ledger)
    write_snapshot(target, window(30.0, [[NOW, 30.0]]))
    start = argparse.Namespace(group="pace", action="note", record="x-1", moment="start")
    commands.note(start, tmp_path, env, NOW, found)
    write_snapshot(target, window(42.5, [[NOW + 600, 42.5]]))
    done = argparse.Namespace(group="pace", action="note", record="x-1", moment="done")
    commands.note(done, tmp_path, env, NOW + 600, found)
    assert ledger.notes == []
    assert kept(tmp_path, "x-1") == [
        f"[pace start] five_hour=30.0 resets_at={FIVE_RESET} working_sessions=0 by=manual",
        f"[pace done] five_hour=42.5 resets_at={FIVE_RESET} change=12.5 type=task"
        " working_sessions=0 by=manual",
    ]
    later = window(5.0, [[NOW + 900, 5.0]], resets=FIVE_RESET + 5 * 3600)
    write_snapshot(target, later)
    commands.note(done, tmp_path, env, NOW + 900, found)
    assert "change=unknown_crossed_reset type=task" in kept(tmp_path, "x-1")[-1]


def test_orch_pace_note_done_without_a_start_is_refused(tmp_path: Path) -> None:
    write_snapshot(tmp_path / "statusline.json", window(30.0, [[NOW, 30.0]]))
    done = argparse.Namespace(group="pace", action="note", record="x-2", moment="done")
    env = local_env(tmp_path)
    with pytest.raises(log.RefusedError, match="orch pace note x-2 start"):
        commands.note(done, tmp_path, env, NOW, tracker(tmp_path, FakeLedger()))
