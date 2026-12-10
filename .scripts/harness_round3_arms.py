from __future__ import annotations

import argparse
import json
from pathlib import Path

UNSET = {"CLAUDE_CODE_SESSION_ID": None}
ARMS = {
    "P": {"mode": "plain", "arguments": ["--tools", "default"]},
    "O": {"mode": "full-basicly", "wheel": "old", "arguments": ["--tools", "default"]},
    "N": {"mode": "full-basicly", "wheel": "new", "arguments": ["--tools", "default"]},
    "N-bash": {"mode": "full-basicly", "wheel": "new", "arguments": ["--tools", "Bash"]},
}


def snapshots(old_wheel: Path, new_wheel: Path) -> dict[str, dict[str, object]]:
    wheels = {"old": old_wheel, "new": new_wheel}
    made = {}
    for name, arm in ARMS.items():
        shown: dict[str, object] = {"files": {}, "environment": dict(UNSET), **arm}
        if "wheel" in shown:
            path = wheels[str(shown["wheel"])].resolve()
            if path.suffix != ".whl" or not path.is_file():
                raise ValueError(f"arm {name} needs an existing wheel file, not {path}")
            shown["wheel"] = str(path)
        made[name] = shown
    return made


def write_arms(old_wheel: Path, new_wheel: Path, folder: Path) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    flags = []
    for name, arm in snapshots(old_wheel, new_wheel).items():
        path = folder / f"{name}.json"
        path.write_text(json.dumps(arm, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        flags.append(f"{name}={path}")
    return flags


def main() -> int:
    parser = argparse.ArgumentParser(
        description="write the four round-3 arm snapshots: P, O, N and N-bash"
    )
    parser.add_argument("--old-wheel", type=Path, required=True, help="the O wheel (v0.65.0)")
    parser.add_argument("--new-wheel", type=Path, required=True, help="the N wheel (main)")
    parser.add_argument("--folder", type=Path, required=True, help="where the snapshots go")
    args = parser.parse_args()
    for flag in write_arms(args.old_wheel, args.new_wheel, args.folder):
        print(f"--arm {flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
