from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from basicly import release, release_pins

RELEASE_HEADING_RE = re.compile(r"## v(?P<version>\d+\.\d+\.\d+) - ")


def newest_release(root: Path) -> str | None:
    changelog = root / release.CHANGELOG_FILE
    if not changelog.is_file():
        return None
    for line in changelog.read_text(encoding="utf-8").splitlines():
        if line.startswith("## ") and not line.startswith(release.UNRELEASED_HEADING):
            found = RELEASE_HEADING_RE.match(line)
            return found.group("version") if found else None
    return None


def _order(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def older_pins(root: Path, newest: str) -> list[str]:
    named = []
    for version in sorted(release_pins.pinned_versions(root), key=_order):
        if _order(version) < _order(newest):
            sites = release.pin_sites(root, version)
            named += [f"{site.path.as_posix()} (v{version})" for site in sites] or [f"v{version}"]
    return named


def stale_refusal(root: Path, states: dict[str, str]) -> str | None:
    newest = newest_release(root)
    if newest is None:
        return "no release heading found; the newest CHANGELOG.md section must be ## vX.Y.Z - DATE"
    older = older_pins(root, newest)
    if not older:
        return None
    tag = f"v{newest}"
    state = states.get(tag) or release_pins.release_state(root, tag)
    if state == "error":
        return f"gh release view failed for {tag}; run it by hand to see why"
    if state != "published":
        return None
    return (
        f"{tag} is published, but install pins name an older release: "
        f"{', '.join(older)}; run basicly release-pins {newest} --issue RECORD-ID"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Say whether every install pin in the repository names a published release."
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository root")
    args = parser.parse_args(argv)
    tags = [f"v{version}" for version in sorted(release_pins.pinned_versions(args.root))]
    if not tags:
        print("no install pin found; the pin files or the pin pattern changed")
        return 1
    states = {tag: release_pins.release_state(args.root, tag) for tag in tags}
    failed = [tag for tag, state in states.items() if state == "error"]
    if failed:
        print(f"gh release view failed for {', '.join(failed)}; run it by hand to see why")
        return 1
    missing = [tag for tag, state in states.items() if state != "published"]
    if missing:
        print(
            f"install pins name unpublished releases: {', '.join(missing)}; keep the pins on a "
            "published release and run basicly release-pins VERSION after the publish"
        )
        return 1
    stale = stale_refusal(args.root, states)
    if stale:
        print(stale)
        return 1
    print(f"install pins name published releases: {', '.join(tags)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
