from __future__ import annotations

import argparse
import json
import os
import re
import subprocess  # nosec B404
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

INSTALL_PIN = re.compile(r"(?:basicly@v|/releases/download/v|basicly-)(?P<version>\d+\.\d+\.\d+)")


def pinned_tags(paths: Iterable[Path]) -> list[str]:
    found = {
        f"v{match.group('version')}"
        for path in paths
        for match in INSTALL_PIN.finditer(path.read_text(encoding="utf-8"))
    }
    return sorted(found)


def published(tag: str, repo: str) -> bool:
    shown = subprocess.run(  # nosec B603 B607
        ["gh", "release", "view", tag, "--repo", repo, "--json", "isDraft"],
        capture_output=True,
        text=True,
        check=False,
    )
    if shown.returncode != 0:
        return False
    try:
        return json.loads(shown.stdout).get("isDraft") is False
    except ValueError:
        return False


def unpublished(tags: Iterable[str], check: Callable[[str], bool]) -> list[str]:
    return [tag for tag in tags if not check(tag)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Say whether every install pin in the given files names a published release."
    )
    parser.add_argument("--repo", required=True, help="OWNER/NAME of the release repository")
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)
    tags = pinned_tags(args.paths)
    missing = unpublished(tags, lambda tag: published(tag, args.repo))
    ready = bool(tags) and not missing
    if missing:
        print(
            f"install pins name unpublished releases: {', '.join(missing)}; the site is not "
            "deployed now, and the release workflow deploys it once the release is published"
        )
    elif not tags:
        print("no install pin found; the site is not deployed")
    else:
        print(f"install pins name published releases: {', '.join(tags)}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with Path(output).open("a", encoding="utf-8") as stream:
            stream.write(f"published={'true' if ready else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
