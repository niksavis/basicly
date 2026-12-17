from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path, PurePosixPath

from basicly import consumer_proof, proof_consumers, verify_shard
from basicly.config import load_verify_config

REPO_ROOT = Path(__file__).resolve().parent.parent
WHEEL_PATH = re.compile(r"\S+/dist/\S+\.whl")
TEST_FILE = re.compile(r"^(\S+\.test\.\w+):$")
PASSED_CHECK = re.compile(r"^  (\S+): PASS\b")


def shown(argv: proof_consumers.Argv) -> str:
    return " ".join(argv)


def sections(text: str, commands: set[str]) -> list[tuple[str, list[str]]]:
    found: list[tuple[str, list[str]]] = []
    body: list[str] = []
    for line in text.splitlines():
        command = WHEEL_PATH.sub(consumer_proof.WHEEL, line.removeprefix("$ "))
        if line.startswith("$ "):
            body = []
            if command in commands:
                found.append((command, body))
        else:
            body.append(line)
    return found


def difference(expected: Counter[str], ran: Counter[str], what: str) -> list[str]:
    return [
        f"{what} {name} ran {ran[name]} time(s), expected {expected[name]}"
        for name in sorted(expected.keys() | ran.keys())
        if ran[name] != expected[name]
    ]


def lost_checks(
    split: proof_consumers.Split, total: int, lines: list[str], clone: Path
) -> list[str]:
    words = split.shard
    if verify_shard.CHECK_OPTION not in words:
        return []
    named = {after for word, after in pairwise(words) if word == verify_shard.CHECK_OPTION}
    expected = Counter({
        check.name: total if check.name in named else 1
        for check in load_verify_config(clone).for_mode("full")
        if not check.local_only
    })
    ran = Counter(match[1] for line in lines if (match := PASSED_CHECK.match(line)))
    return difference(expected, ran, f"{shown(split.command)}: check")


def problems(
    consumer: proof_consumers.Consumer, total: int, logs: list[str], clone: Path
) -> list[str]:
    parts = [proof_consumers.part(consumer, f"{index}/{total}") for index in range(1, total + 1)]
    expected = Counter(shown(argv) for part in parts for argv in part.ci)
    ran = [section for text in logs for section in sections(text, set(expected))]
    found = [] if len(logs) == total else [f"{len(logs)} log(s), expected {total}"]
    found += difference(expected, Counter(command for command, _ in ran), "command")
    for split in consumer.splits:
        mine = {
            shown(proof_consumers.shard_argv(split, f"{index}/{total}"))
            for index in range(1, total + 1)
        }
        lines = [line for command, body in ran if command in mine for line in body]
        found += lost_checks(split, total, lines, clone)
        listed = Counter(
            path.name for pattern in split.files for path in clone.glob(pattern) if path.is_file()
        )
        if split.files and not listed:
            found.append(f"{shown(split.command)}: no file in the clone matches {split.files}")
        tested = Counter(
            PurePosixPath(match[1]).name
            for line in lines
            if split.files and (match := TEST_FILE.match(line))
        )
        found += difference(listed, tested, f"{shown(split.command)}: test file")
    return [f"{consumer.name}: {problem}" for problem in found]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare the logs of all parts of a consumer proof with the whole proof"
    )
    parser.add_argument("--logs", type=Path, required=True, help="folder with the logs")
    parser.add_argument("--clones", type=Path, required=True, help="folder with the clones")
    parser.add_argument("parts", nargs="+", metavar="NAME=N", help="a consumer and its parts")
    args = parser.parse_args(argv)
    listed = {c.name: c for c in proof_consumers.consumers(REPO_ROOT)}
    found: list[str] = []
    for item in args.parts:
        name, _, total = item.partition("=")
        if name not in listed or not total.isdigit() or int(total) < 1:
            parser.error(f"{item!r} is not NAME=N with a name of {', '.join(sorted(listed))}")
        logs = [
            path.read_text(encoding="utf-8", errors="replace")
            for path in sorted(args.logs.rglob(f"{name}.log"))
        ]
        found += problems(listed[name], int(total), logs, args.clones / name)
    for line in found:
        print(f"consumer-proof-parts: {line}", file=sys.stderr)
    if not found:
        print(f"consumer-proof-parts: every command and test file ran once: {' '.join(args.parts)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
