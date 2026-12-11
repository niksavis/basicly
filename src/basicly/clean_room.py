from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from basicly.upstreams import SKILLS_DIR, all_entries, rel

CLEAN_ROOM_DIR = Path(".basicly/core/clean-room")
FROZEN_FILE = CLEAN_ROOM_DIR / "frozen.yaml"
SCAN_COMMAND = (
    ".basicly/core/skills/clean-room/scripts/similarity_scan.py"
    " --source UPSTREAM_TEXT --target SKILL_FOLDER --stored --json"
)
MAX_RUN_WORDS = 12
SHINGLE_WORDS = 8
MAX_SHARE = 0.02
TEXT_SUFFIXES = frozenset({
    ".md",
    ".py",
    ".yaml",
    ".yml",
    ".html",
    ".txt",
    ".json",
    ".js",
    ".sh",
    ".toml",
})


def scan_path(repo_root: Path, skill: str, source: str) -> Path:
    return repo_root / CLEAN_ROOM_DIR / f"{skill}--{source}.json"


def frozen(repo_root: Path) -> tuple[set[tuple[str, str]], list[str]]:
    path = repo_root / FROZEN_FILE
    if not path.is_file():
        return set(), []
    where = rel(path, repo_root)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    pairs = data.get("pairs") if isinstance(data, dict) else None
    if not isinstance(data, dict) or not str(data.get("retirer") or "").strip():
        return set(), [f"{where}: needs a 'retirer' record id and a 'pairs' list"]
    if not isinstance(pairs, list):
        return set(), [f"{where}: needs a 'pairs' list of SKILL--SOURCE names"]
    held: set[tuple[str, str]] = set()
    problems: list[str] = []
    for item in pairs:
        skill, _, source = str(item).partition("--")
        if not skill or not source:
            problems.append(f"{where}: pair {item!r} is not SKILL--SOURCE")
        else:
            held.add((skill, source))
    return held, problems


def folder_digest(folder: Path) -> str:
    hasher = hashlib.sha256()
    found = (p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES)
    for path in sorted(found):
        name = path.relative_to(folder).as_posix()
        body = path.read_bytes().replace(b"\r\n", b"\n")
        hasher.update(name.encode("utf-8") + b"\0" + body + b"\0")
    return hasher.hexdigest()


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _looser(limits: object) -> bool:
    if not isinstance(limits, dict):
        return True
    run = _number(limits.get("max_run_words"))
    shingle = _number(limits.get("shingle_words"))
    share = _number(limits.get("max_share"))
    return (
        run is None
        or share is None
        or run > MAX_RUN_WORDS
        or shingle != SHINGLE_WORDS
        or share > MAX_SHARE
    )


def _scan_problem(path: Path, repo_root: Path, folder: Path) -> str | None:
    where = rel(path, repo_root)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return f"{where}: is not a similarity-scan result; rerun {SCAN_COMMAND} {where}"
    if not isinstance(data, dict) or _looser(data.get("threshold")):
        return (
            f"{where}: the scan used looser limits than {MAX_RUN_WORDS} words, "
            f"{SHINGLE_WORDS}-word shingles and share {MAX_SHARE}; rerun it with the defaults"
        )
    files = data.get("files")
    if (
        data.get("passed") is not True
        or not isinstance(files, list)
        or not files
        or any(not isinstance(item, dict) or item.get("over") is not False for item in files)
    ):
        return f"{where}: the scan did not pass; rewrite the shared text clean-room and scan again"
    stored = data.get("target_sha256")
    if not isinstance(stored, str):
        return f"{where}: holds no target_sha256; rerun {SCAN_COMMAND} {where}"
    if stored != folder_digest(folder):
        return (
            f"{where}: is stale, because the skill folder changed after the scan; "
            f"rerun {SCAN_COMMAND} {where}"
        )
    return None


def violations(repo_root: Path) -> list[str]:
    held, problems = frozen(repo_root)
    listed = rel(repo_root / FROZEN_FILE, repo_root)
    pairs = {(entry.skill, entry.source) for entry in all_entries(repo_root)}
    for skill, source in sorted(pairs):
        path = scan_path(repo_root, skill, source)
        name = f"{skill}--{source}"
        if (skill, source) in held:
            if path.exists():
                problems.append(
                    f"{listed}: {name} has a stored scan; remove it from the frozen list"
                )
        elif not path.is_file():
            where = rel(repo_root / SKILLS_DIR / skill / "skill.yaml", repo_root)
            target = rel(path, repo_root)
            problems.append(
                f"{where}: upstream {source!r} has no stored clean-room scan; "
                f"run {SCAN_COMMAND} {target}"
            )
        elif problem := _scan_problem(path, repo_root, repo_root / SKILLS_DIR / skill):
            problems.append(problem)
    for skill, source in sorted(held - pairs):
        problems.append(
            f"{listed}: {skill}--{source} names no upstream entry; remove it from the frozen list"
        )
    return problems
