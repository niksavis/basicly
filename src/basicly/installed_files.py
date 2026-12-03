from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from itertools import batched
from pathlib import Path

from . import checkout

RECORD = "basicly-installed.json"
GONE = ""
LOCAL_CONFIG = "basicly.local.toml"
SOURCES = (".basicly-local/", "basicly.d/", "basicly.toml")


def _record(repo_root: Path) -> Path | None:
    found = checkout.git(["rev-parse", "--git-path", RECORD], cwd=repo_root, check=False)
    return repo_root / found.stdout.strip() if found.returncode == 0 else None


def _changed(repo_root: Path) -> set[str] | None:
    listed = checkout.git(
        ["status", "--porcelain", "-z", "-uall", "--no-renames"], cwd=repo_root, check=False
    )
    if listed.returncode != 0:
        return None
    return {entry[3:] for entry in listed.stdout.split("\0") if entry}


def _contents(repo_root: Path, names: Iterable[str]) -> dict[str, str]:
    found = {name: GONE for name in names if not (repo_root / name).exists()}
    present = sorted(name for name in names if (repo_root / name).is_file())
    for batch in batched(present, 100, strict=False):
        hashed = checkout.git(["hash-object", "--", *batch], cwd=repo_root, check=False)
        if hashed.returncode == 0:
            found.update(zip(batch, hashed.stdout.split(), strict=True))
    return found


def _known(record: Path) -> dict[str, str]:
    try:
        found = json.loads(record.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return found if isinstance(found, dict) else {}


@contextmanager
def recorded(repo_root: Path, *overlays: Path, write: bool) -> Iterator[None]:
    record = _record(repo_root) if write else None
    dirty = _changed(repo_root) if record else None
    if record is None or dirty is None:
        yield
        return
    known = _known(record)
    held = _contents(repo_root, dirty & known.keys())
    mine = {name for name in dirty if name not in held or held[name] != known[name]}
    sources = (*SOURCES, *(f"{one.as_posix()}/" for one in overlays))
    trusted = not (
        (repo_root / LOCAL_CONFIG).exists() or any(name.startswith(sources) for name in mine)
    )
    try:
        yield
    finally:
        names = (_changed(repo_root) or set()) - mine if trusted else set()
        written = _contents(repo_root, names)
        record.write_text(json.dumps(written, indent=2, sort_keys=True) + "\n", encoding="utf-8")
