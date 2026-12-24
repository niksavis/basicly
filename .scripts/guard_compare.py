import concurrent.futures
import json
import lzma
import os
import subprocess
import sys
from pathlib import Path

LOST_LIMIT = 20


def code(guard: str, tool: str, text: str) -> int:
    payload = {"tool_name": tool, "tool_input": {"command": text}, "cwd": "/nowhere"}
    env = {k: v for k, v in os.environ.items() if k not in {"CI", "GITHUB_ACTIONS"}}
    done = subprocess.run(
        [sys.executable, guard, "claude", "pre"],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    return done.returncode


def main() -> int:
    base, head, part, parts = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    texts = json.loads(lzma.decompress(Path("trial/refused.json.xz").read_bytes()))
    rows = list(enumerate(texts))[part::parts]
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        before = list(pool.map(lambda row: code(base, *row[1]), rows))
        after = list(pool.map(lambda row: code(head, *row[1]), rows))
    lost = [
        index
        for (index, _), old, new in zip(rows, before, after, strict=True)
        if old == 2 and new != 2
    ]
    odd = sorted({value for value in after if value != 2})
    print(f"texts {len(rows)} base {before.count(2)} head {after.count(2)} lost {len(lost)}")
    print(f"other head codes {odd} lost numbers {lost[:LOST_LIMIT]}")
    return 1 if lost or not before.count(2) else 0


if __name__ == "__main__":
    sys.exit(main())
