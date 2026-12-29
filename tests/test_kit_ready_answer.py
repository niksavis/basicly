from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load
from tests.tracker_process_fixture import recorded_review

CLI = REPO_ROOT / KIT_RELATIVE / "cli.py"
answers = _load(REPO_ROOT / KIT_RELATIVE / "ready_answer.py", "ready_answer_test")
cli = _load(CLI, "ready_answer_test_cli")
MARK = "from the stored answer"
TRIGGER = "When a record is open, I want it listed, so I can pick it."
SHAPED = ("--description", TRIGGER, "--acceptance", "- it is seen", "--requirements", "- none")


class _Project:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.ledger = root / "ledger"
        self.ledger.mkdir()
        (root / "state").mkdir()
        self.environ = {
            name: held
            for name, held in os.environ.items()
            if not name.startswith(("BASICLY", "XDG_", "GIT_"))
        } | {"BASICLY_TRACKER_STATE": str(root / "state"), "HOME": str(root)}

    def run(self, *words: str) -> str:
        done = subprocess.run(
            [sys.executable, str(CLI), *words],
            cwd=self.root,
            env=self.environ,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert not done.stderr, done.stderr
        return done.stdout

    def create(self, title: str) -> None:
        names = ("--title", title, "--prefix", "one", *SHAPED)
        done = self.run("create", str(self.ledger), *names)
        assert "refused" not in done, done
        recorded_review(cli, self.ledger, json.loads(done)["record"])

    def ready(self) -> str:
        return self.run("ready", str(self.ledger), "--limit", "20")

    def stored(self) -> list[Path]:
        return sorted((self.root / "state" / answers.FOLDER).glob("*.json"))

    def settle(self) -> str:
        time.sleep(0.15)
        self.ready()
        time.sleep(0.15)
        text = self.ready()
        (path,) = self.stored()
        held = json.loads(path.read_text(encoding="utf-8"))
        assert held["text"] + "\n" == text
        path.write_text(json.dumps(held | {"text": MARK}), encoding="utf-8")
        assert self.ready() == MARK + "\n"
        return text


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Project:
    monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
    made = _Project(tmp_path)
    made.create("the first task")
    return made


def test_a_list_after_a_new_record_shows_it(project: _Project) -> None:
    assert "the first task" in project.settle()

    project.create("the second task")

    assert "the second task" in project.ready()


@pytest.mark.parametrize("change", ["same size and time", "new file", "settings", "shorter"])
def test_a_changed_input_ends_the_stored_answer(project: _Project, change: str) -> None:
    assert "the first task" in project.settle()
    events = next(project.ledger.glob("events*.jsonl"))
    if change == "same size and time":
        at, raw = events.stat(), events.read_bytes()
        events.write_bytes(raw.replace(b"the first task", b"the other task"))
        os.utime(events, ns=(at.st_atime_ns, at.st_mtime_ns))
        assert events.stat().st_size == at.st_size
        assert "the first task" not in project.ready()
    elif change == "new file":
        (project.ledger / "a-new-file").write_text("", encoding="utf-8")
    elif change == "settings":
        (project.root / ".basicly-tracker.toml").write_text("", encoding="utf-8")
    else:
        events.write_bytes(b"")

    assert MARK not in project.ready()


def test_an_answer_is_not_given_for_other_words_or_another_state_folder(project: _Project) -> None:
    project.settle()

    assert MARK not in project.run("ready", str(project.ledger), "--limit", "1")
    assert MARK not in project.run("ready", str(project.ledger), "--mine")
    project.environ["BASICLY_TRACKER_SESSION"] = "other"
    assert MARK not in project.ready()


@pytest.mark.parametrize("text", ["", "{", "[]", '{"key": 1}'])
def test_a_damaged_answer_is_not_used(project: _Project, text: str) -> None:
    good = project.settle()
    (path,) = project.stored()
    path.write_text(text, encoding="utf-8")

    assert project.ready() == good


def test_an_input_that_changed_a_moment_ago_is_not_trusted(tmp_path: Path) -> None:
    source = tmp_path / "events"
    source.write_text("one", encoding="utf-8")
    now = time.time_ns()
    watch = answers.Watch()
    watch("open", (str(source), "r", 0))

    assert not watch.unchanged(now)
    assert watch.unchanged(now + 1_000_000_000)
    watch("subprocess.Popen", ("git", ["git"], None, None))
    assert not watch.unchanged(now + 1_000_000_000)


def test_the_age_of_the_view_is_not_the_stored_one(tmp_path: Path) -> None:
    fetched = tmp_path / answers.FETCHED_NAME
    fetched.write_text("1000.0\n", encoding="utf-8")
    text = '{"stale": "the tracker view is 45 s old; a write refreshes it"}'
    at, note = answers._age({str(fetched): None}, text)
    path = tmp_path / "answer.json"
    held = {"key": ["k"], "until": 1105.0, "fetched": at, "note": note, "inputs": {}, "text": text}
    path.write_text(json.dumps(held), encoding="utf-8")

    assert answers._held(path, ["k"], 1070.0) == text.replace("45", "70")
    assert answers._held(path, ["k"], 1105.0) is None
    assert answers._held(path, ["k"], 1000.0) is None
