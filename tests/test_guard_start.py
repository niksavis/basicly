from __future__ import annotations

import importlib.util
import json
import os
import shlex
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"
TOP_THREE = [
    {"record": "demo-a", "title": "First ready"},
    {"record": "demo-b", "title": "Second ready"},
    {"record": "demo-c", "title": "Third ready"},
    {"record": "demo-d", "title": "Fourth ready"},
]


def _module() -> Any:
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location(
        "guard_start_under_test", HOOKS / "guard_start.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GS = _module()


class Spawned:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **_options: object) -> None:
        self.calls.append(argv)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    vault = tmp_path / "vault"
    vault.mkdir()
    (root / ".basicly-tracker.toml").write_text(
        f'vault = "{vault.as_posix()}"\nprefix = "demo"\n', encoding="utf-8"
    )
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    found = GS.place(root)
    found.view.mkdir(parents=True)
    (found.view / GS.VIEW_KEY).write_text("view-1\n", encoding="utf-8")
    return root


def _store(root: Path, base: str | None = None, records: list[dict] = TOP_THREE) -> None:
    found = GS.place(root)
    held = base if base is not None else GS.kit("ready_store").base(found.view / GS.VIEW_KEY)
    entries = {GS.ASKED: {"count": 4, "records": records}}
    (found.view / "ready.json").write_text(json.dumps({"base": held, "entries": entries}), "utf-8")


def _start(
    root: Path, capsys: pytest.CaptureFixture[str], spawn: Spawned | None = None
) -> list[str]:
    assert GS.start({"cwd": str(root)}, spawn or Spawned(), lambda: 1000.0) == 0
    return capsys.readouterr().out.splitlines()


def _take(record: str) -> list[str]:
    return [
        f"next free task {record}, claim: basicly-tracker claim .basicly/ledger {record}",
        f"commit subject: type(scope): subject ({record})",
    ]


def test_a_warm_start_prints_the_count_the_top_three_and_the_pointer(repo: Path, capsys) -> None:
    _store(repo)
    spawn = Spawned()

    shown = _start(repo, capsys, spawn)

    assert shown == [
        "ready: 4 records; `basicly tracker ready` lists them",
        "  demo-a First ready",
        "  demo-b Second ready",
        "  demo-c Third ready",
        *_take("demo-a"),
        GS.POINTER,
    ]
    assert len(spawn.calls) == 1
    assert spawn.calls[0][2:3] == ["refresh"]


def test_a_changed_view_marker_labels_the_stored_list(repo: Path, capsys) -> None:
    _store(repo)
    (GS.place(repo).view / GS.VIEW_KEY).write_text("view-2\n", encoding="utf-8")

    shown = _start(repo, capsys)

    assert shown[0].endswith(GS.STALE)
    assert len(shown) == 7


def test_the_first_start_of_another_kit_version_shows_the_last_stored_list(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _store(repo)
    before = GS.place(repo).view
    monkeypatch.setattr(GS.kit("ready_store"), "_VIEW_CODE", ["f" * 64])
    monkeypatch.setattr(GS.kit("ready_store"), "_CODE", ["f" * 64])

    shown = _start(repo, capsys)

    assert GS.place(repo).view == before
    assert shown[0] == "ready: 4 records; `basicly tracker ready` lists them" + GS.STALE
    assert shown[1] == "  demo-a First ready"

    mine = GS.kit("vault_lists").folder(before.parent, "pending", "demo")
    mine.mkdir()
    (mine / GS.VIEW_KEY).write_text("view-1\n", encoding="utf-8")
    (mine / "ready.json").write_text((before / "ready.json").read_text("utf-8"), "utf-8")
    assert GS.place(repo).view == mine


def test_the_own_answer_is_shown_after_another_kit_version_wrote_last(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _store(repo)
    store = GS.place(repo).view / "ready.json"
    mine = json.loads(store.read_text("utf-8"))
    other = {GS.ASKED: {"count": 1, "records": [{"record": "demo-z", "title": "Other"}]}}
    view = mine["base"].split(" ", 2)[2]
    text = {
        "base": f"1 {'e' * 64} {view}",
        "entries": other,
        "others": {mine["base"]: mine["entries"]},
    }
    store.write_text(json.dumps(text), "utf-8")

    shown = _start(repo, capsys)

    assert shown[0] == "ready: 4 records; `basicly tracker ready` lists them"
    assert shown[1] == "  demo-a First ready"


def test_no_stored_answer_and_no_status_names_the_bootstrap(repo: Path, capsys) -> None:
    shown = _start(repo, capsys)

    assert shown == ["tracker: run `basicly tracker bootstrap`"]


def test_a_failed_refresh_replaces_the_pointer_line(repo: Path, capsys) -> None:
    _store(repo)
    status = GS.place(repo).clone / GS.STATUS_NAME
    status.write_text(json.dumps({"at": "T1", "ok": False, "reason": "vault unreachable"}), "utf-8")

    shown = _start(repo, capsys)

    assert len(shown) == 7
    assert shown[6] == (
        "tracker refresh failed at T1: vault unreachable; run `basicly tracker bootstrap`"
    )


def _stop_a_push(root: Path, fetched: float) -> None:
    clone = GS.place(root).clone
    clones = GS.kit("vault_clone")
    held = clones.Clone("", clone, False)
    line = {"id": "q1", "at": 900.0}
    (clone / GS.kit("vault_queue").QUEUE_NAME).write_text(json.dumps(line) + "\n", "utf-8")
    (clone / clones.FETCHED_NAME).write_text(f"{fetched}\n", "utf-8")
    trouble = clones.vault_trouble
    stopped = trouble.git_runner.GitTimeoutError("the push did not finish within 2.75 s")
    sent = trouble.Sent("that limit comes from the deadline", ("q1",))
    trouble.failed(held, "push", stopped, 950.0, sent)


@pytest.mark.parametrize(
    ("fetched", "said"),
    [
        (940.0, "tracker: the last push to the vault is not confirmed yet"),
        (960.0, "tracker: not shared since 00:15 UTC: 1 entry, run sync"),
    ],
)
def test_the_start_names_a_push_that_is_not_confirmed(
    repo: Path, capsys, fetched: float, said: str
) -> None:
    _store(repo)
    _stop_a_push(repo, fetched)

    shown = _start(repo, capsys)

    assert shown[-2:] == [said, GS.POINTER]


def test_the_start_names_a_missing_entry_without_a_stored_ready_list(repo: Path, capsys) -> None:
    _stop_a_push(repo, 960.0)

    shown = _start(repo, capsys)

    assert shown[-1] == "tracker: not shared since 00:15 UTC: 1 entry, run sync"


def test_a_running_refresh_blocks_a_second_one_until_its_lock_is_stale(repo: Path) -> None:
    found = GS.place(repo)
    spawn = Spawned()

    assert GS.start_refresh(found, spawn, lambda: 1000.0) is True
    assert GS.start_refresh(found, spawn, lambda: 1000.0) is False
    lock = found.clone / GS.LOCK_NAME
    os.utime(lock, (0, 0))
    assert GS.start_refresh(found, spawn, lambda: GS.LOCK_STALE_S + 1) is True
    assert len(spawn.calls) == 2


def test_a_failed_refresh_records_its_reason_and_frees_the_lock(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = GS.place(repo)
    assert GS.start_refresh(found, Spawned(), lambda: 1000.0)

    def refused(_root: Path, _clock: object) -> None:
        raise ValueError("Tracker memory could not be refreshed.")

    monkeypatch.setattr(GS.kit("bootstrap"), "run", refused)

    assert GS.refresh(found.root, found.clone) == 0
    held = json.loads((found.clone / GS.STATUS_NAME).read_text(encoding="utf-8"))
    assert held["ok"] is False
    assert held["reason"] == "Tracker memory could not be refreshed."
    assert not (found.clone / GS.LOCK_NAME).exists()


def test_the_session_brief_follows_the_lines(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _store(repo)
    monkeypatch.setattr(GS.kit("briefs"), "show", lambda *_args: "> an earlier prompt")
    payload = {"cwd": str(repo), "source": "startup", "session_id": "s-1"}

    assert GS.start(payload, Spawned(), lambda: 1000.0) == 0
    shown = capsys.readouterr().out.splitlines()

    assert shown[6] == GS.POINTER
    assert shown[7:] == ["", "> an earlier prompt"]


def test_a_folder_without_a_tracker_names_the_bootstrap(tmp_path: Path, capsys) -> None:
    (tmp_path / ".git").mkdir()

    assert _start(tmp_path, capsys) == [GS.NO_TRACKER]


def test_a_ledger_without_a_record_prints_nothing_after_a_read(tmp_path: Path, capsys) -> None:
    ledger = tmp_path / ".basicly" / "ledger"
    ledger.mkdir(parents=True)
    (ledger / "events-0001.jsonl").touch()
    listed = subprocess.run(
        [sys.executable, str(GS.KIT_DIR / "cli.py"), "list", str(ledger)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert listed.returncode == 0, listed.stderr
    assert (ledger / "snapshot.jsonl").is_file()

    assert GS.start({"cwd": str(tmp_path)}, Spawned(), lambda: 1000.0) == 0

    assert capsys.readouterr().out == ""


def test_the_view_key_name_is_the_kit_one() -> None:
    assert GS.VIEW_KEY == GS.kit("vault_pending").KEY_NAME


def test_the_task_to_take_is_the_first_one_nobody_holds(repo: Path, capsys) -> None:
    held = {**TOP_THREE[0], "holder": {"name": "another"}}
    _store(repo, records=[held, *TOP_THREE[1:]])

    assert _start(repo, capsys)[4:6] == _take("demo-b")


def test_a_list_where_every_task_is_held_names_none_to_take(repo: Path, capsys) -> None:
    _store(repo, records=[{**row, "holder": {"name": "another"}} for row in TOP_THREE])

    shown = _start(repo, capsys)

    assert len(shown) == 5
    assert shown[4] == GS.POINTER


def test_long_titles_keep_the_start_within_1000_characters(repo: Path, capsys) -> None:
    _store(repo, records=[{**row, "title": "word " * 200} for row in TOP_THREE])
    _stop_a_push(repo, 960.0)

    shown = "\n".join(_start(repo, capsys))

    assert len(shown) <= 1000
    assert _take("demo-a")[0] in shown


def test_the_longest_start_stays_within_1000_characters(repo: Path, capsys) -> None:
    rows = [
        {"record": f"a-long-project-prefix-gtb19bg.3268{n}", "title": "word " * 200}
        for n in range(3)
    ]
    _store(repo, base="an older view", records=rows)
    status = GS.place(repo).clone / GS.STATUS_NAME
    failed = {"at": "2026-12-11T17:00:00+00:00", "ok": False, "reason": "x" * GS.REASON_CAP}
    status.write_text(json.dumps(failed), "utf-8")
    _stop_a_push(repo, 960.0)

    shown = "\n".join(_start(repo, capsys))

    assert len(shown) <= 1000
    assert "not shared since 00:15 UTC: 1 entry, run sync" in shown
    assert f"commit subject: type(scope): subject ({rows[0]['record']})" in shown


def test_with_no_engine_the_printed_claim_command_claims_the_task(tmp_path: Path) -> None:
    root = tmp_path / "consumer"
    core = root / ".basicly" / "core"
    ignored = shutil.ignore_patterns("__pycache__")
    shutil.copytree(HOOKS, core / "hooks", ignore=ignored)
    shutil.copytree(HOOKS.parent / "kit", core / "kit", ignore=ignored)
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

    def run(*argv: str) -> str:
        done = subprocess.run(
            argv, cwd=root, env=env, input="{}", capture_output=True, text=True, check=False
        )
        assert done.returncode == 0, done.stderr
        return done.stdout

    run("git", "init", "-q")
    run("git", "config", "basicly.holder", "Dev A")
    made = run(
        sys.executable,
        ".basicly/core/kit/tracker/cli.py",
        "create",
        ".basicly/ledger",
        "--prefix",
        "acme",
        "--title",
        "Save a note",
        "--field",
        "issue_type=task",
        "--description",
        "When I write a note, I want it saved, so I can read it later.",
        "--acceptance",
        "- [ ] the note is saved",
    )
    record = json.loads(made)["record"]

    shown = run(sys.executable, ".basicly/core/hooks/guard.py", "claude", "start")

    opening = f"next free task {record}, claim: "
    command = next(line for line in shown.splitlines() if line.startswith(opening))
    words = shlex.split(command.removeprefix(opening))
    assert words[:2] == ["python3", ".basicly/core/kit/tracker/cli.py"]
    assert json.loads(run(sys.executable, *words[1:]))["record"] == record
    assert f"commit subject: type(scope): subject ({record})" in shown

    run(
        sys.executable,
        ".basicly/core/kit/tracker/cli.py",
        "update",
        ".basicly/ledger",
        record,
        "--status",
        "deferred",
    )
    assert run(sys.executable, ".basicly/core/hooks/guard.py", "claude", "start").startswith(
        "ready: 0 records; "
    )


def test_a_config_without_a_vault_names_the_missing_setting(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".basicly-tracker.toml").write_text('prefix = "demo"\n', encoding="utf-8")

    assert GS.start({"cwd": str(repo)}) == 0
    shown = capsys.readouterr().out.splitlines()

    assert shown[0].startswith("tracker: start-up read failed: ")
    assert shown[0].endswith('set vault, as in vault = "URL"')
    assert "ConfigError" not in shown[0]


def test_another_read_failure_keeps_the_bootstrap_remedy() -> None:
    assert GS.read_failure(OSError("disk")) == (
        "tracker: start-up read failed (OSError); run `basicly tracker bootstrap`"
    )


def test_a_deep_checkout_keeps_the_missing_setting(tmp_path: Path) -> None:
    root = tmp_path.joinpath(*["deep-folder-name"] * 14)
    (root / ".git").mkdir(parents=True)
    (root / ".basicly-tracker.toml").write_text('prefix = "demo"\n', encoding="utf-8")

    with pytest.raises(ValueError) as raised:
        GS.place(root)
    line = GS.read_failure(raised.value)

    assert line.startswith("tracker: start-up read failed: ...")
    assert line.endswith('set vault, as in vault = "URL"')
