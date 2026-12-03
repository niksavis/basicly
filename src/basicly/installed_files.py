from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import batched
from pathlib import Path

from . import checkout

RECORD = "basicly-installed.json"
GONE = ""


def _record(repo_root: Path) -> Path | None:
    found = checkout.git(["rev-parse", "--git-path", RECORD], cwd=repo_root, check=False)
    return repo_root / found.stdout.strip() if found.returncode == 0 else None


def _changed(repo_root: Path) -> dict[str, str]:
    listed = checkout.git(
        ["status", "--porcelain", "-z", "-uall", "--no-renames"], cwd=repo_root, check=False
    )
    found = {entry[3:]: GONE for entry in listed.stdout.split("\0") if entry}
    present = [name for name in found if (repo_root / name).is_file()]
    for names in batched(present, 100, strict=False):
        hashed = checkout.git(["hash-object", "--", *names], cwd=repo_root).stdout.split()
        found.update(zip(names, hashed, strict=True))
    return found


def _known(record: Path) -> dict[str, str]:
    try:
        found = json.loads(record.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return found if isinstance(found, dict) else {}


@contextmanager
def recorded(repo_root: Path, *, write: bool) -> Iterator[None]:
    record = _record(repo_root) if write else None
    if record is None:
        yield
        return
    before, known = _changed(repo_root), _known(record)
    try:
        yield
    finally:
        written = {
            name: content
            for name, content in _changed(repo_root).items()
            if name not in before or known.get(name) == before[name]
        }
        record.write_text(json.dumps(written, indent=2, sort_keys=True) + "\n", encoding="utf-8")
