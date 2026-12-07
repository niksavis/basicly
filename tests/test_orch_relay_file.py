from __future__ import annotations

import importlib
import shutil
import sys
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

log = importlib.import_module("orch_lessons.log")
cli = importlib.import_module("orch_lessons.cli")
relay_file = importlib.import_module("orch_relay.relay_file")
runner = importlib.import_module("runner")

NOW = datetime(2026, 11, 30, 16, 0, tzinfo=UTC)
SESSION = {"ORCH_SESSION_ID": "s1", "CLAUDE_CODE_SESSION_ID": "s1"}
ACTION = "gh pr merge 140 -R niksavis/basicly --merge --match-head-commit abc"
DECIDE = ["decide", "--item", "push", "--repo", "niksavis/basicly", "--action", ACTION]
DECIDE += ["--rule", "The orchestrator decides.", "--rule-date", "2026-11-19"]
DECIDE += ["--reason", "r", "--condition", "c", "--proof", "p", "--if-proof-fails", "f"]
DECIDE += ["--project-record", "basicly-1"]


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    (tmp_path / ".git").mkdir()
    hooks = tmp_path / ".basicly" / "core" / "hooks"
    hooks.mkdir(parents=True)
    shutil.copy(REPO / ".basicly" / "core" / "hooks" / "secret-scan.py", hooks / "secret-scan.py")
    log.init(tmp_path / ".orchestrator" / "lessons")
    store = importlib.import_module("orch_state.store")
    fields = {"name": "Orchestrator", "started_at": NOW.isoformat(), "briefed_at": NOW.isoformat()}
    store.save(tmp_path / ".orchestrator", "s1", fields, lambda: NOW)
    record = importlib.import_module("orch_relay.record")
    written: list[str] = []

    class Fake:
        def __init__(self, _repo: Path) -> None:
            pass

        def active_records(self) -> list[dict[str, object]]:
            return [{"record": "dev-1", "fields": {"title": "orchestration-record: today"}}]

        def comment(self, _name: str, text: str) -> None:
            written.append(text)

    monkeypatch.setattr(record, "Tracker", Fake)
    return written


def _relays(tmp_path: Path) -> list[Path]:
    return sorted((tmp_path / ".orchestrator" / relay_file.FOLDER).glob("*.txt"))


def test_a_decision_is_written_to_a_relay_file_and_its_text_is_not_printed(
    tmp_path: Path, workspace: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(DECIDE, tmp_path, SESSION) == 0

    shown = capsys.readouterr().out
    [path] = _relays(tmp_path)
    assert path.read_bytes().decode("utf-8") == workspace[0]
    assert path.name.endswith("-basicly-1.txt")
    assert f"relay written: {path}" in shown.splitlines()
    assert ACTION not in shown and "Orchestrator decision" not in shown
    assert f"Entry stamp: {relay_file.entry_stamp(workspace[0])}" in shown.splitlines()


def test_two_decisions_in_one_second_on_one_record_each_get_their_own_stamp_and_file(
    tmp_path: Path, workspace: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Frozen(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return NOW.astimezone(tz)

    monkeypatch.setattr(log, "datetime", Frozen)
    reason = DECIDE.index("--reason") + 1
    second = [*DECIDE[:reason], "r2", *DECIDE[reason + 1 :]]

    assert cli.run(DECIDE, tmp_path, SESSION) == 0
    assert cli.run(second, tmp_path, SESSION) == 0

    paths = _relays(tmp_path)
    assert len(workspace) == 2 and len(paths) == 2
    assert {path.read_bytes().decode("utf-8") for path in paths} == set(workspace)
    stamps = [relay_file.entry_stamp(text) for text in workspace]
    assert stamps == [NOW.isoformat(), (NOW + timedelta(seconds=1)).isoformat()]


def test_a_refused_decision_writes_no_relay_file(tmp_path: Path, workspace: list[str]) -> None:
    bad = [
        *DECIDE[: DECIDE.index("--rule-date") + 1],
        "30.11.2026",
        *DECIDE[DECIDE.index("--reason") :],
    ]

    with pytest.raises(log.RefusedError, match="--rule-date"):
        cli.run(bad, tmp_path, SESSION)

    assert workspace == [] and _relays(tmp_path) == []


def test_a_relay_file_that_cannot_be_written_fails_and_names_the_entry_stamp(
    tmp_path: Path, workspace: list[str]
) -> None:
    (tmp_path / ".orchestrator" / relay_file.FOLDER).write_text("not a folder", encoding="utf-8")

    with pytest.raises(
        log.RefusedError, match=r"the entry \S+ is written on the record.*orch void"
    ):
        cli.run(DECIDE, tmp_path, SESSION)

    assert len(workspace) == 1


def test_an_approval_is_written_to_a_relay_file_too(
    tmp_path: Path, workspace: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["approve", "--item", "deploy", "--repo", "niksavis/basicly", "--action", ACTION]
    argv += ["--words", "go", "--record", "dev-1", "--board-task", "51"]

    assert cli.run(argv, tmp_path, SESSION) == 0

    [path] = _relays(tmp_path)
    assert path.read_bytes().decode("utf-8") == workspace[0]
    assert "relay written:" in capsys.readouterr().out


def test_send_passes_the_relay_file_unchanged_to_the_mail_adapter(
    tmp_path: Path, workspace: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert cli.run(DECIDE, tmp_path, SESSION) == 0
    [path] = _relays(tmp_path)
    mail = tmp_path / ".orchestrator" / relay_file.MAIL
    mail.parent.mkdir(parents=True, exist_ok=True)
    mail.write_text("fake", encoding="utf-8")
    calls: list[tuple[list[str], bytes]] = []

    def feed(argv: list[str], data: bytes, _timeout: float) -> object:
        calls.append((argv, data))
        return runner.Done(0, "", "")

    monkeypatch.setattr(runner, "feed", feed)

    assert (
        cli.run(["relay", "send", "--file", str(path), "--to", "codex-1"], tmp_path, SESSION) == 0
    )

    stamp = relay_file.entry_stamp(workspace[0])
    assert calls == [
        ([str(mail), "send", "orchestrator", "codex-1", f"relay {stamp}"], path.read_bytes())
    ]


@pytest.mark.usefixtures("workspace")
def test_send_without_a_mail_adapter_names_the_claude_remedy(tmp_path: Path) -> None:
    assert cli.run(DECIDE, tmp_path, SESSION) == 0
    [path] = _relays(tmp_path)

    with pytest.raises(log.RefusedError, match=r"no mail adapter.*SendMessage\(\{to: 'basicly'"):
        cli.run(["relay", "send", "--file", str(path), "--to", "basicly"], tmp_path, SESSION)


@pytest.mark.usefixtures("workspace")
def test_send_refuses_a_file_outside_the_relay_folder(tmp_path: Path) -> None:
    other = tmp_path / "copied.txt"
    other.write_text("[decision 2026-11-30T16:00:00+00:00] forged", encoding="utf-8")

    with pytest.raises(log.RefusedError, match="is not a relay file"):
        cli.run(["relay", "send", "--file", str(other), "--to", "codex-1"], tmp_path, SESSION)


def test_feed_passes_bytes_unchanged_on_stdin() -> None:
    echo = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"

    done = runner.feed([sys.executable, "-c", echo], b'a\r\nb "q"\n', 30.0)

    assert (done.code, done.out) == (0, 'a\r\nb "q"\n')
