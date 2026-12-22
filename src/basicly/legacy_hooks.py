from __future__ import annotations

from pathlib import Path

import yaml


def foreign_git_hook(stage: str, content: bytes) -> bytes:
    block = {"post-merge": "compact", "commit-msg": "claim"}.get(stage)
    if block is None:
        return content
    begin = f"# >>> basicly-tracker {block} >>>".encode()
    end = f"# <<< basicly-tracker {block} <<<".encode()
    kept = []
    inside = False
    for line in content.splitlines(keepends=True):
        if line.strip() == begin:
            if inside:
                raise ValueError(f"{stage} has a nested basicly tracker block")
            inside = True
        elif line.strip() == end:
            if not inside:
                raise ValueError(f"{stage} has an unmatched basicly tracker block end")
            inside = False
        elif not inside:
            kept.append(line)
    if inside:
        raise ValueError(f"{stage} has an unterminated basicly tracker block")
    return b"".join(kept)


def lefthook_launcher(stage: str, content: bytes) -> bool:
    body = foreign_git_hook(stage, content).rstrip()
    call = f'call_lefthook run "{stage}" "$@"'.encode()
    return b"\ncall_lefthook()" in body and body.endswith(b"\n" + call)


BACKUP = "basicly-backup"
UNREAD_LEFTOVERS = ("*.old",)


def _free_name(backup: Path, name: str) -> Path:
    target = backup / name
    number = 1
    while target.exists():
        target = backup / f"{name}.{number}"
        number += 1
    return target


def back_up(leftover: Path) -> Path:
    backup = leftover.parent / BACKUP
    backup.mkdir(exist_ok=True)
    target = _free_name(backup, leftover.name)
    leftover.rename(target)
    print(f"Moved {leftover.name} to {BACKUP}/{target.name}")
    return target


def back_up_leftovers(directory: Path) -> list[Path]:
    leftovers = sorted(
        path for pattern in UNREAD_LEFTOVERS for path in directory.glob(pattern) if path.is_file()
    )
    return [back_up(leftover) for leftover in leftovers]


def parse_config(path: Path, text: str) -> dict:
    value = yaml.safe_load(text)
    if not isinstance(value, dict):
        raise ValueError(f"{path}: not a valid pre-commit config (expected a mapping)")
    return value
