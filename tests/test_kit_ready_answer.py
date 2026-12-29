from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.kit_deployment_helpers import KIT_RELATIVE, REPO_ROOT, _load
from tests.test_kit_vault_share import bare

CLI = REPO_ROOT / KIT_RELATIVE / "cli.py"
answers = _load(REPO_ROOT / KIT_RELATIVE / "ready_answer.py", "ready_answer_test")
__all__ = ["bare"]
MARK = "from the stored answer"
TRIGGER = "When a record is open, I want it listed, so I can pick it."
SHAPED = ("--description", TRIGGER, "--acceptance", "- it is seen", "--requirements", "- none")
SHAPED = (*SHAPED, "--field", "issue_type=task")


class _Project:
    def __init__(self, root: Path) -> None:
        self.root, self.command = root, CLI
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
            [sys.executable, str(self.command), *words],
            cwd=self.root,
            env=self.environ,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert not done.stderr, done.stderr
        return done.stdout

    def create(self, title: str) -> str:
        names = ("--title", title, "--prefix", "one", *SHAPED)
        done = self.run("create", str(self.ledger), *names)
        assert "refused" not in done, done
        record = json.loads(done)["record"]
        check = {"criterion": "- it is seen", "command": ["true"], "expected": "it is seen"}
        self.run("review", str(self.ledger), record, "--evidence", json.dumps({"checks": [check]}))
        return record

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
def project(tmp_path: Path) -> _Project:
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


class _Shared(_Project):
    def __init__(self, root: Path, vault: Path) -> None:
        root.mkdir()
        super().__init__(root)
        self.ledger = Path(".basicly/ledger")
        link = f'vault = "{vault.as_posix()}"\nprefix = "one"\n'
        (root / ".basicly-tracker.toml").write_text(link, encoding="utf-8")
        self.environ |= {"BASICLY_HOLDER": root.name, "BASICLY_TRACKER_SESSION": root.name}


def test_a_shared_list_shows_the_writes_of_both_computers(tmp_path: Path, bare: Path) -> None:
    here, there = _Shared(tmp_path / "here", bare), _Shared(tmp_path / "there", bare)
    first = here.create("the first task")
    here.settle()

    here.run("update", str(here.ledger), first, "--field", "title=the renamed task")
    assert "the renamed task" in here.settle()

    there.create("the task of the other computer")
    sent = there.run("sync", "--vault", bare.as_posix())
    synced = here.run("sync", "--vault", bare.as_posix())
    assert "the task of the other computer" in here.settle(), sent + synced


PROBE = """
import json, os, runpy, sys
seen, asked = set(), os.stat
def stat(path, *rest, **named):
    if isinstance(path, (str, os.PathLike)):
        seen.add(os.path.join(os.getcwd(), os.fspath(path)))
    return asked(path, *rest, **named)
os.stat, folder = stat, os.path.dirname(sys.argv[1])
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    os.stat = asked
    (stored,) = os.scandir(os.path.join(os.environ["BASICLY_TRACKER_STATE"], "answers"))
    known = json.loads(open(stored).read())["inputs"]
    lost = [
        path for path in seen
        if path not in known and os.path.dirname(path) not in known and not os.path.isdir(path)
        and path.startswith(os.environ["HOME"]) and os.path.basename(path) != "used.at"
        and "answers" not in path
    ]
    print(json.dumps(sorted(lost)), file=sys.stderr)
"""


def test_each_file_that_a_shared_list_looks_at_is_an_input_of_the_stored_answer(
    tmp_path: Path, bare: Path
) -> None:
    here = _Shared(tmp_path / "here", bare)
    here.create("the first task")
    time.sleep(0.15)
    here.ready()
    for path in here.stored():
        path.unlink()
    time.sleep(0.15)

    looked = [sys.executable, "-c", PROBE, str(CLI), "ready", str(here.ledger), "--limit", "20"]
    done = subprocess.run(
        looked, cwd=here.root, env=here.environ, capture_output=True, text=True, check=False
    )

    assert done.stderr.splitlines()[-1:] == ["[]"], done.stderr


def test_a_slow_first_list_after_a_change_is_stored_and_printed_one_time(
    tmp_path: Path, bare: Path
) -> None:
    kit = tmp_path / "kit"
    shutil.copytree(CLI.parent, kit, ignore=shutil.ignore_patterns("__pycache__"))
    module = kit / "ready_answer.py"
    text = module.read_text(encoding="utf-8")
    slow = f"SLOW_S = {answers.SLOW_S}\n"
    assert slow in text
    module.write_text(text.replace(slow, "SLOW_S = 0.0\n"), encoding="utf-8")
    here = _Shared(tmp_path / "here", bare)
    here.command = kit / "cli.py"
    here.ready()
    here.create("the first task")
    for path in here.stored():
        path.unlink()

    first = here.ready()

    assert json.loads(first)["count"] == 1
    (path,) = here.stored()
    held = json.loads(path.read_text(encoding="utf-8"))
    assert held["text"] + "\n" == first
    path.write_text(json.dumps(held | {"text": MARK}), encoding="utf-8")
    assert here.ready() == MARK + "\n"
    here.create("the second task")
    assert "the second task" in here.ready()


def test_a_quick_first_list_is_not_looked_at_again(tmp_path: Path, bare: Path) -> None:
    here = _Shared(tmp_path / "here", bare)
    here.create("the first task")

    here.ready()

    assert not here.stored()
