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


BACKUP = "basicly-backup"


def _free_name(backup: Path, name: str) -> Path:
    target = backup / name
    number = 1
    while target.exists():
        target = backup / f"{name}.{number}"
        number += 1
    return target


def back_up(path: Path) -> None:
    backup = path.parent / BACKUP
    backup.mkdir(exist_ok=True)
    target = _free_name(backup, path.name)
    link = path.readlink() if path.is_symlink() else None
    if link is None or link.is_absolute():
        path.rename(target)
    else:
        target.symlink_to(Path("..") / link)
        path.unlink()
    print(f"Moved {path.name} to {BACKUP}/{target.name}")


def parse_config(path: Path, text: str) -> dict:
    value = yaml.safe_load(text)
    if not isinstance(value, dict):
        raise ValueError(f"{path}: not a valid pre-commit config (expected a mapping)")
    return value
