from __future__ import annotations

import json
import os
import random
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_claim import _load

vault_chain = _load("basicly_tracker_kit_vault_chain", "vault_chain.py")
vault_shapes = vault_chain.vault_shapes
git_runner = vault_chain.git_runner
WRITERS = ("a" * 32, "b" * 32)
ROOT_FILES = ("vault.toml", "FORMAT.md", "reader.py", "README.md")


def _line(writer: str, number: int, text: str = "one") -> bytes:
    event = {"kind": "comment", "writer": writer, "id": f"{number:032x}", "record": "x", "t": text}
    return json.dumps(event, sort_keys=True).encode() + b"\n"


def _head(writer: str) -> bytes:
    return json.dumps({"kind": "segment", "writer": writer}, sort_keys=True).encode() + b"\n"


EDITS = {
    "append": lambda old, line: old + line,
    "append two": lambda old, line: old + line + line.replace(b'"x"', b'"y"'),
    "no end": lambda old, line: old + line[:-1],
    "carriage returns": lambda old, line: old + line[:-1] + b"\r\n",
    "a lone carriage return": lambda old, line: old + line[:-1] + b"\r" + line,
    "no UTF-8": lambda old, line: old + line.replace(b'"one"', b'"\xff\xfe"'),
    "a line sign": lambda old, line: old + line.replace(b'"one"', '"\u2028"'.encode()),
    "an empty line": lambda old, line: old + b"\n" + line,
    "broken": lambda old, _line: old + b"{\n",
    "changed before": lambda old, line: old.replace(b'"one"', b'"two"', 1) + line,
    "shorter": lambda old, _line: old[: old.rfind(b"\n", 0, -1) + 1],
    "empty": lambda _old, _line: b"",
    "same text": lambda old, _line: old,
}


class _Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.files: dict[str, bytes] = {}
        self.stream = bytearray()
        self.count = 0

    def commit(self, changed: dict[str, bytes | None], *, merge: int = 0) -> None:
        self.count += 1
        self.stream += b"commit refs/heads/main\nmark :%d\n" % self.count
        self.stream += b"committer t <t@example.invalid> %d +0000\ndata 1\nc\n" % self.count
        if merge:
            self.stream += b"merge :%d\n" % merge
        for path, text in changed.items():
            if text is None:
                self.files.pop(path, None)
                self.stream += b"D %s\n" % path.encode()
                continue
            self.files[path] = text
            self.stream += b"M 100644 inline %s\ndata %d\n%s\n" % (path.encode(), len(text), text)

    def edit(self, name: str, writer: str, part: int = 1) -> None:
        path = f"log/{writer}/{part:05}.jsonl"
        old = self.files.get(path, _head(writer))
        self.commit({path: EDITS[name](old, _line(writer, self.count))})

    def build(self) -> Path:
        env = {name: text for name, text in os.environ.items() if not name.startswith("GIT_")}
        start = ["git", "init", "-q", "--bare", "--object-format=sha1", str(self.path)]
        subprocess.run(start, check=True, env=env)
        given = ["git", "fast-import", "--quiet"]
        subprocess.run(given, cwd=self.path, input=bytes(self.stream), check=True, env=env)
        return self.path


def _both(vault: Path) -> tuple[list[Any], list[Any], Any]:
    parents = vault_shapes.first_parent_entries(vault, "main")
    chain = vault_chain.Chain(vault, parents)
    plain = [vault_shapes.classify(vault, commit) for commit in parents]
    fast = [
        vault_shapes.classify(vault, commit, parents=of, source=chain)
        for commit, of in parents.items()
    ]
    return plain, fast, chain


@pytest.mark.parametrize("seed", range(6))
def test_many_commits_read_together_give_the_same_verdicts_as_one_by_one(
    tmp_path: Path, seed: int
) -> None:
    chosen = random.Random(seed)
    store = _Store(tmp_path / "vault")
    store.commit(dict.fromkeys(ROOT_FILES, b"x\n"))
    names = [*EDITS, *["append"] * len(EDITS)]
    chosen.shuffle(names)
    for name in names:
        store.edit(name, chosen.choice(WRITERS), chosen.choice((1, 1, 2)))
    path = next(p for p in store.files if p.startswith("log/"))
    store.commit({"log/a name with ü.jsonl": b"{}\n"})
    store.commit({path: store.files[path] + _line(WRITERS[0], 900)}, merge=3)
    store.commit({f"log/{w}/00001.jsonl": _head(w) + _line(w, 901) for w in WRITERS})
    store.commit({path: None})
    store.edit("append", WRITERS[1])

    plain, fast, _chain = _both(store.build())

    assert fast == plain
    assert {verdict.valid for verdict in plain} == {True, False}


@pytest.mark.parametrize("name", EDITS)
def test_each_edit_between_two_appends_gives_the_same_verdicts(tmp_path: Path, name: str) -> None:
    store = _Store(tmp_path / "vault")
    store.commit({"vault.toml": b"x\n"})
    for edit in ("append", "append", name, "append", "append"):
        store.edit(edit, WRITERS[0])

    plain, fast, _chain = _both(store.build())

    assert fast == plain


def test_a_store_of_appends_is_read_with_a_fixed_number_of_git_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _Store(tmp_path / "vault")
    store.commit(dict.fromkeys(ROOT_FILES, b"x\n"))
    for number in range(60):
        store.edit("append", WRITERS[number % 2])
    vault = store.build()
    parents = vault_shapes.first_parent_entries(vault, "main")
    asked = []
    feed, run = git_runner.feed, git_runner.run
    monkeypatch.setattr(git_runner, "feed", lambda *a, **k: asked.append(a[0]) or feed(*a, **k))
    monkeypatch.setattr(git_runner, "run", lambda *a, **k: asked.append(a[0]) or run(*a, **k))

    commits = [*parents][1:]
    chain = vault_chain.source(vault, parents, commits)
    verdicts = [
        vault_shapes.classify(vault, commit, parents=parents[commit], source=chain)
        for commit in commits
    ]

    assert all(verdict.valid for verdict in verdicts)
    assert len(asked) == 3
