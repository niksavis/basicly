from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.tracker_process_fixture import review_payload

REPO_ROOT = Path(__file__).parent.parent
KIT_DIR = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"
TRIGGER = "When a user runs it, I want it done, so I can go on."


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cli = _load(KIT_DIR / "cli.py", "tracker_cli")
events = cli.events
snapshot = cli.snapshot

_BLOCKER = '''\
import runpy
import sys


class RefuseEngine:
    """Turn any basicly import into a failure, wherever in the stack it happens."""

    def find_spec(self, name, path=None, target=None):
        if name == "basicly" or name.startswith("basicly."):
            raise AssertionError("the kit imported the engine: " + name)
        return None


sys.meta_path.insert(0, RefuseEngine())
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


@pytest.fixture
def consumer(tmp_path: Path) -> Path:

    shutil.copytree(KIT_DIR, tmp_path / "tracker", ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path


def _blocked(consumer: Path, script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", _BLOCKER, str(script), *args],
        cwd=consumer,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_engine_is_importable_in_the_same_environment(consumer: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-c", "import basicly; print(basicly.__name__)"],
        cwd=consumer,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "basicly"


def test_the_blocker_fails_a_script_that_does_import_the_engine(consumer: Path) -> None:
    leak = consumer / "leak.py"
    leak.write_text("import basicly\n", encoding="utf-8")
    proc = _blocked(consumer, leak)
    assert proc.returncode != 0
    assert "the kit imported the engine: basicly" in proc.stderr


def test_a_consumer_without_the_engine_creates_reads_and_queries(consumer: Path) -> None:
    entry = consumer / "tracker" / "cli.py"
    ledger = consumer / "ledger"

    created = _blocked(consumer, entry, "create", str(ledger), "--prefix", "acme", "--title", "a")
    assert created.returncode == 0, created.stderr
    assert created.stderr == ""
    record = json.loads(created.stdout)["record"]
    assert record.startswith("acme-")

    shown = _blocked(consumer, entry, "show", str(ledger), record)
    assert shown.returncode == 0, shown.stderr
    assert json.loads(shown.stdout)["fields"]["title"] == "a"

    queried = _blocked(consumer, entry, "list", str(ledger), "--status", "open")
    assert queried.returncode == 0, queried.stderr
    report = json.loads(queried.stdout)
    assert report["count"] == 1
    assert [held["record"] for held in report["records"]] == [record]


def test_a_consumer_without_the_engine_walks_a_whole_unit_of_work(consumer: Path) -> None:

    entry = consumer / "tracker" / "cli.py"
    ledger = str(consumer / "ledger")

    def kit(*args: str) -> dict:
        proc = _blocked(consumer, entry, args[0], ledger, *args[1:])
        assert proc.returncode == 0, proc.stderr or proc.stdout
        return json.loads(proc.stdout)

    shaped = ("--description", TRIGGER, "--acceptance", "- it runs", "--requirements", "- stdlib")
    root = kit("create", "--prefix", "acme", "--title", "ship it")["record"]
    first = kit("child", root, "--title", "parse", "--field", "priority=1", *shaped)["record"]
    second = kit("child", root, "--title", "render", "--field", "priority=1", *shaped)["record"]
    kit("dep", second, first, "--type", "blocks")
    kit("update", first, "--add-label", "cut-a")
    for record in (first, second):
        kit("comment", record, "Agree the observable check that it runs with the standard library.")
        reference = kit("show", record)["comment_log"][-1]["seq"]
        kit("review", record, "--evidence", json.dumps(review_payload(("it runs",), reference)))

    assert [row["record"] for row in kit("ready")["records"]] == [first]
    assert {row["record"] for row in kit("blocked")["records"]} == {root, second}

    checks = [
        {
            "criterion": "it runs",
            "command": ["fixture-check", "it runs"],
            "result": "it runs",
            "exit_code": 0,
        }
    ]
    kit("confirm", first, "--evidence", json.dumps({"checks": checks}))
    kit("close", first, "--reason", "The parser runs using only the standard library.")

    assert [row["record"] for row in kit("ready")["records"]] == [second]
    assert kit("stats")["by_status"] == {"closed": 1, "open": 2}


def test_the_consumer_writes_only_inside_its_own_directory(consumer: Path) -> None:
    entry = consumer / "tracker" / "cli.py"
    proc = _blocked(consumer, entry, "create", str(consumer / "ledger"), "--prefix", "acme")
    assert proc.returncode == 0, proc.stderr
    written = {path.relative_to(consumer).as_posix() for path in consumer.rglob("*.jsonl")}
    assert written == {"ledger/events-0001.jsonl"}


def test_create_appends_the_created_event_then_the_status_event(tmp_path: Path) -> None:
    written = cli.create_record(tmp_path / "l", {"title": "a"}, prefix="acme")
    assert [event.kind for event in written] == [events.KIND_CREATED, events.KIND_STATUS]
    assert written[0].record == written[1].record
    assert written[1].payload["status"] == cli.arguments.DEFAULT_STATUS


def test_two_creates_mint_distinct_records(tmp_path: Path) -> None:
    ledger = tmp_path / "l"
    first = cli.create_record(ledger, {}, prefix="acme")[0].record
    second = cli.create_record(ledger, {}, prefix="acme")[0].record
    assert first != second
    assert sorted(snapshot.load(ledger).records) == sorted([first, second])


def test_the_ledger_lock_is_released_after_a_create(tmp_path: Path) -> None:
    ledger = tmp_path / "l"
    cli.create_record(ledger, {}, prefix="acme")
    with events.LedgerLock(ledger, timeout_s=0) as successor:
        assert successor.held


def test_a_field_value_that_is_json_keeps_its_type(tmp_path: Path) -> None:
    written = cli.create_record(
        tmp_path / "l", cli._fields("a", ["priority=1", 'labels=["x"]']), prefix="acme"
    )
    assert written[0].payload["priority"] == 1
    assert written[0].payload["labels"] == ["x"]


def test_a_field_value_that_is_not_json_is_the_literal_string() -> None:
    assert cli._fields("", ["note=fix the parser"])["note"] == "fix the parser"
    assert cli._fields("", ["when=2026-08-16"])["when"] == "2026-08-16"


def test_the_title_is_stored_under_the_field_name_the_scheduler_reads() -> None:
    assert cli._fields("a title", [])[cli.scheduler.TITLE_FIELD] == "a title"


def test_an_injected_redactor_is_applied_to_the_write(tmp_path: Path) -> None:
    ledger = tmp_path / "l"
    code = cli.main(
        ["create", str(ledger), "--prefix", "acme", "--title", "a token"],
        redact=lambda text: "<redacted>" if "token" in text else text,
    )
    assert code == cli.EXIT_OK
    assert [state.fields["title"] for state in snapshot.load(ledger).records.values()] == [
        "<redacted>"
    ]


def test_without_a_redactor_the_text_is_stored_as_typed(tmp_path: Path) -> None:
    written = cli.create_record(tmp_path / "l", {"title": "a token"}, prefix="acme")
    assert written[0].payload["title"] == "a token"


def test_a_query_narrows_by_status_and_by_limit(tmp_path: Path) -> None:
    ledger = tmp_path / "l"
    open_record = cli.create_record(ledger, {}, prefix="acme")[0].record
    cancelled = cli.create_record(ledger, {}, prefix="acme")[0].record
    cli.commands.close(
        ledger, [cancelled], reason="This fixture card is no longer needed.", resolution="cancelled"
    )
    assert [held["record"] for held in cli.query_records(ledger, status="open")] == [open_record]
    assert len(cli.query_records(ledger)) == 2
    assert len(cli.query_records(ledger, limit=1)) == 1


def test_a_tombstoned_record_leaves_the_query_and_stays_readable(tmp_path: Path) -> None:
    ledger = tmp_path / "l"
    record = cli.create_record(ledger, {}, prefix="acme")[0].record
    events.append(ledger, [events.Draft(record, events.KIND_TOMBSTONE, {})])
    assert cli.query_records(ledger) == []
    held = cli.read_record(ledger, record)
    assert held is not None
    assert held["tombstoned"] is True


def test_a_swallowed_write_is_reported_not_raised(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "l"
    record = cli.create_record(ledger, {}, prefix="acme")[0].record
    skipped = {"record": record, "events": [], "appended": False}
    for verb in (
        ["update", "--status", "blocked"],
        ["close", "--reason", "No longer needed.", "--resolution", "cancelled"],
    ):
        argv = [verb[0], str(ledger), record, *verb[1:]]
        assert cli.main(argv) == cli.EXIT_OK
        capsys.readouterr()
        assert cli.main(argv) == cli.EXIT_OK
        report = json.loads(capsys.readouterr().out)
        assert {key: report[key] for key in skipped} == skipped
        assert report["owed"]


def test_an_unknown_record_is_refused_and_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.create_record(tmp_path / "l", {}, prefix="acme")
    assert cli.main(["show", str(tmp_path / "l"), "acme-zzzz"]) == cli.EXIT_REFUSED
    assert json.loads(capsys.readouterr().out) == {
        "schema": "basicly.tracker.show.v1",
        "record": "acme-zzzz",
        "found": False,
    }


def test_a_directory_that_is_not_a_ledger_is_refused_not_answered_as_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["show", str(tmp_path / "absent"), "acme-zzzz"]) == cli.EXIT_REFUSED
    assert "is not a ledger directory" in json.loads(capsys.readouterr().out)["refused"]
    assert not (tmp_path / "absent").exists()


def test_a_field_pair_without_a_value_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["create", str(tmp_path / "l"), "--prefix", "acme", "--field", "priority"]
    assert cli.main(argv) == cli.EXIT_REFUSED
    assert "is not name=value" in json.loads(capsys.readouterr().out)["refused"]
    assert not (tmp_path / "l").exists()


def test_an_unusable_prefix_is_refused_by_the_id_rules(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["create", str(tmp_path / "l"), "--prefix", "ac-me"]) == cli.EXIT_REFUSED
    assert "prefix" in json.loads(capsys.readouterr().out)["refused"]


def test_show_carries_both_directions_of_the_dependency_graph(tmp_path: Path) -> None:

    ledger = tmp_path / "l"
    root = cli.create_record(ledger, {"title": "ship it"}, prefix="acme")[0].record
    child = cli.commands.create_child(ledger, root, {"title": "parse"})[0].record

    parent = cli.read_record(ledger, root)
    assert parent is not None
    assert parent["dependencies"] == []
    assert parent["dependents"] == [
        {"id": child, "dependency_type": "parent-child", "status": "open", "title": "parse"}
    ]

    held = cli.read_record(ledger, child)
    assert held is not None
    assert held["dependencies"] == [
        {"id": root, "dependency_type": "parent-child", "status": "open", "title": "ship it"}
    ]
    assert held["dependents"] == []


def test_a_record_with_no_edges_renders_both_keys_empty(tmp_path: Path) -> None:
    ledger = tmp_path / "l"
    record = cli.create_record(ledger, {}, prefix="acme")[0].record

    shown = cli.read_record(ledger, record)

    assert shown is not None
    assert (shown["dependencies"], shown["dependents"]) == ([], [])


def _report(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    return json.loads(capsys.readouterr().out)


def test_a_write_naming_the_repository_root_is_refused_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".git").mkdir()

    argv = ["create", str(tmp_path), "--prefix", "acme", "--title", "a"]
    assert cli.main(argv) == cli.EXIT_REFUSED
    assert "is a repository, not a ledger" in _report(capsys)["refused"]
    assert sorted(path.name for path in tmp_path.iterdir()) == [".git"]


def test_a_read_naming_the_repository_root_is_refused_not_answered_as_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".basicly" / "ledger").mkdir(parents=True)

    assert cli.main(["list", str(tmp_path)]) == cli.EXIT_REFUSED
    assert "is a repository, not a ledger" in _report(capsys)["refused"]
    assert sorted(path.name for path in tmp_path.iterdir()) == [".basicly"]


def test_a_read_of_a_directory_holding_no_ledger_is_refused_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    elsewhere = tmp_path / "src"
    elsewhere.mkdir()
    (elsewhere / "main.py").write_text("", encoding="utf-8")

    assert cli.main(["ready", str(elsewhere)]) == cli.EXIT_REFUSED
    assert "holds no ledger" in _report(capsys)["refused"]
    assert [path.name for path in elsewhere.iterdir()] == ["main.py"]


def test_an_empty_ledger_directory_reads_as_an_empty_backlog(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / ".basicly" / "ledger"
    ledger.mkdir(parents=True)

    assert cli.main(["ready", str(ledger)]) == cli.EXIT_OK
    assert _report(capsys)["count"] == 0


@pytest.mark.parametrize(
    ("command", "extra", "version"),
    [
        ("list", (), 1),
        ("show", ("RECORD",), 1),
        ("blocked", (), 1),
        ("stats", (), 1),
        ("shards", (), 1),
        ("fsck", (), 1),
        ("dor", ("RECORD",), 2),
    ],
)
def test_every_read_names_its_schema(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    command: str,
    extra: tuple[str, ...],
    version: int,
) -> None:
    ledger = tmp_path / "ledger"
    cli.main(["create", str(ledger), "--prefix", "acme", "--title", "a"])
    record = _report(capsys)["record"]

    cli.main([command, str(ledger), *(record if one == "RECORD" else one for one in extra)])

    assert _report(capsys)["schema"] == f"basicly.tracker.{command}.v{version}"


def test_a_schema_the_view_declares_is_kept(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    cli.main(["create", str(ledger), "--prefix", "acme", "--title", "a"])
    capsys.readouterr()

    cli.main(["ready", str(ledger)])

    assert _report(capsys)["schema"] == cli.scheduler.SCHEMA


def test_a_refusal_and_a_blocking_section_use_different_keys(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"

    assert cli.main(["create", str(ledger), "--prefix", "acme", "--title", "a"]) == cli.EXIT_OK
    shaped = _report(capsys)
    assert shaped["schema"] == "basicly.tracker.create.v2"
    assert "## Context" in shaped["blocking"]
    assert "refused" not in shaped

    assert cli.main(["show", str(ledger), "acme-zzzz"]) == cli.EXIT_REFUSED
    assert "blocking" not in _report(capsys)


@pytest.mark.parametrize("command", ["create", "update", "child"])
def test_every_repeated_shape_flag_is_kept_one_per_line(command: str) -> None:
    positional = ["l"] if command == "create" else ["l", "acme-1"]
    args = cli.arguments.parser().parse_args([
        command,
        *positional,
        "--acceptance",
        "First criterion.",
        "--acceptance",
        "Second criterion.",
        "--requirements",
        "One constraint.",
        "--requirements",
        "Another constraint.",
    ])
    assert args.acceptance == "First criterion.\nSecond criterion."
    assert args.requirements == "One constraint.\nAnother constraint."
