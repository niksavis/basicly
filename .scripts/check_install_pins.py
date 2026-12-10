from __future__ import annotations

import argparse
import sys
from pathlib import Path

from basicly import release_pins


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
    print(f"install pins name published releases: {', '.join(tags)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
