from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from guard_related import RELATED_CAP, own_test

ONE_RUN = re.compile(
    r"(?:cd \.{0,2}/[\w./-]* && )?"
    r"(?:uv run )?(?:python3? -m )?pytest(?P<arguments>(?: [\w./:=,+-]+)*)"
    r"(?: 2>&1)?(?: \| (?:head|tail)(?: -\d+| -n \d+)?)?",
    re.ASCII,
)
ASKS = (["--help"], ["-h"], ["--version"], ["-V"])

Changed = Callable[[], frozenset[str] | None]
Asked = Callable[[list[str], frozenset[str]], str | None]


def grown(files: set[str], changed: frozenset[str], folder: Path) -> frozenset[str]:
    own = {path for path in files if own_test(path, changed) and (folder / path).is_file()}
    many = len(files) > RELATED_CAP and changed | own >= files
    return changed | own if many else changed


def lifted(
    command: str,
    folder: Path,
    changed_of: Changed,
    files_of: Callable[[list[str]], list[str]],
    asked: Asked,
) -> bool:
    run = ONE_RUN.fullmatch(command)
    if run is None or not folder.is_dir():
        return False
    words = run["arguments"].split()
    if words in ASKS:
        return True
    changed, root = changed_of(), f"{folder.absolute().as_posix()}/"
    inside = [word.removeprefix(root) for word in words]
    moved = {path for path in files_of(inside) if path not in files_of(words)}
    if changed is None or not moved <= changed:
        return False
    files = {path.removeprefix("./") for path in files_of(inside)}
    return not asked(inside, grown(files, changed, folder))
