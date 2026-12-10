from __future__ import annotations

import argparse
import json
import os
import re
import subprocess  # nosec B404
import sys
from collections.abc import Iterable
from pathlib import Path

INSTALL_PIN = re.compile(r"(?:basicly@v|/releases/download/v|basicly-)(?P<version>\d+\.\d+\.\d+)")


def pinned_tags(paths: Iterable[Path]) -> list[str]:
    found = {
        f"v{match.group('version')}"
        for path in paths
        for match in INSTALL_PIN.finditer(path.read_text(encoding="utf-8"))
    }
    return sorted(found)


def release_state(tag: str, repo: str) -> str:
    shown = subprocess.run(  # nosec B603 B607
        ["gh", "release", "view", tag, "--repo", repo, "--json", "isDraft"],
        capture_output=True,
        text=True,
        check=False,
    )
    if shown.returncode != 0:
        return "unpublished" if "release not found" in shown.stderr + shown.stdout else "error"
    try:
        draft = json.loads(shown.stdout).get("isDraft")
    except ValueError:
        return "error"
    return "unpublished" if draft else "published"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Say whether every install pin in the given files names a published release."
    )
    parser.add_argument("--repo", required=True, help="OWNER/NAME of the release repository")
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)
    tags = pinned_tags(args.paths)
    if not tags:
        print("no install pin found in the site; the pin pattern or the page changed")
        return 1
    states = {tag: release_state(tag, args.repo) for tag in tags}
    failed = [tag for tag, state in states.items() if state == "error"]
    if failed:
        print(f"gh release view failed for {', '.join(failed)}; run it by hand to see why")
        return 1
    missing = [tag for tag, state in states.items() if state == "unpublished"]
    if missing:
        print(
            f"install pins name unpublished releases: {', '.join(missing)}; the site is not "
            "deployed now, and the release workflow deploys it once the release is published"
        )
    else:
        print(f"install pins name published releases: {', '.join(tags)}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with Path(output).open("a", encoding="utf-8") as stream:
            stream.write(f"published={'false' if missing else 'true'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
