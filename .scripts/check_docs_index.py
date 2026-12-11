from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CONVENTIONS = Path("docs") / "architecture" / "conventions.md"
_LABEL = "docs-index"


def unlisted(repo: Path) -> list[str]:
    conventions = repo / CONVENTIONS
    index = conventions.read_text(encoding="utf-8")
    docs = repo / "docs"
    return sorted(
        path.relative_to(docs).as_posix()
        for path in docs.rglob("*.md")
        if path != conventions
        and path.name not in index
        and f"docs/{path.relative_to(docs).parts[0]}/" not in index
    )


def main(repo: Path = REPO_ROOT) -> int:
    try:
        missing = unlisted(repo)
    except OSError as exc:
        print(f"{_LABEL}: cannot read {CONVENTIONS.as_posix()}: {exc.strerror}", file=sys.stderr)
        return 1
    for name in missing:
        print(
            f"{_LABEL}: docs/{name} is not named by {CONVENTIONS.as_posix()} section 8; "
            "name it there or delete it",
            file=sys.stderr,
        )
    if missing:
        return 1
    print(f"{_LABEL}: every document under docs/ is named by {CONVENTIONS.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
