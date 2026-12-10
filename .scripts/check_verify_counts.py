from __future__ import annotations

import re
import sys
from pathlib import Path

from basicly import config

ARCHITECTURE = Path("docs") / "architecture" / "architecture.md"
HEADING = "### 36.2 The verify pipeline"

_LABEL = "verify-counts"
_ROW = re.compile(r"^\| (fast|full|staged) \| (\d+) \|", re.MULTILINE)
_TOTAL = re.compile(r"declares (\d+) checks in total")


def counts(root: Path) -> dict[str, int]:
    verify = config.load_verify_config(root)
    return {mode: len(verify.for_mode(mode)) for mode in config.VERIFY_MODES}


def total(root: Path) -> int:
    return len(config.load_verify_config(root).checks)


def section(text: str) -> str:
    rest = text[text.index(HEADING) + len(HEADING) :]
    ends = [offset for offset in (rest.find("\n### "), rest.find("\n## ")) if offset != -1]
    return rest[: min(ends)] if ends else rest


def findings(root: Path) -> list[str]:
    try:
        text = (root / ARCHITECTURE).read_text(encoding="utf-8")
    except OSError as exc:
        return [f"cannot read it: {exc.strerror}"]
    if HEADING not in text:
        return [f"it has no '{HEADING}' section"]
    body = section(text)
    documented = {match.group(1): int(match.group(2)) for match in _ROW.finditer(body)}
    found = []
    for mode, count in counts(root).items():
        said = documented.get(mode)
        if said is None:
            found.append(f"{mode}: the table has no row, the configuration has {count}")
        elif said != count:
            found.append(f"{mode}: the table says {said}, the configuration has {count}")
    declared = total(root)
    match = _TOTAL.search(body)
    if match is None:
        found.append(f"total: the text states no total, the configuration has {declared}")
    elif int(match.group(1)) != declared:
        found.append(f"total: the text says {match.group(1)}, the configuration has {declared}")
    return found


def main() -> int:
    found = findings(Path.cwd())
    for finding in found:
        print(f"{_LABEL}: {ARCHITECTURE.as_posix()} section 36.2: {finding}", file=sys.stderr)
    if found:
        print(
            f"{_LABEL}:   update the counts in {ARCHITECTURE.as_posix()} section 36.2 "
            "in the same commit as the verify configuration",
            file=sys.stderr,
        )
        return 1
    print(f"{_LABEL}: {ARCHITECTURE.as_posix()} section 36.2 matches the verify configuration")
    return 0


if __name__ == "__main__":
    sys.exit(main())
