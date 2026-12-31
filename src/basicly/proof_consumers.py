from __future__ import annotations

import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

from basicly import verify_shard
from basicly.consumer_proof_hook import Repair

CONFIG_FILE = "basicly.toml"
SECTION = f"{CONFIG_FILE} [[release.consumers]]"
SHARD = "{shard}"

Argv = tuple[str, ...]


class ProofError(Exception):
    pass


@dataclass(frozen=True)
class Split:
    command: Argv
    shard: Argv
    rest: tuple[Argv, ...] = ()
    files: Argv = ()


@dataclass(frozen=True)
class Consumer:
    name: str
    ci: tuple[Argv, ...]
    path: str = ""
    splits: tuple[Split, ...] = ()
    hook_repair: Repair | None = None


def _argv(value: object) -> Argv | None:
    if isinstance(value, list) and value and all(isinstance(part, str) for part in value):
        return tuple(value)
    return None


def _argvs(value: object) -> tuple[Argv, ...] | None:
    if not isinstance(value, list):
        return None
    found = [_argv(item) for item in value]
    kept = tuple(item for item in found if item is not None)
    return kept if len(kept) == len(found) else None


def _split(name: str, entry: object, ci: tuple[Argv, ...]) -> Split:
    table = entry if isinstance(entry, dict) else {}
    command, shard = _argv(table.get("command")), _argv(table.get("shard"))
    rest = _argvs(table.get("rest", []))
    files = _argv(table["files"]) if "files" in table else ()
    if command is None or shard is None or rest is None or files is None:
        raise ProofError(
            f"{SECTION} {name}: a split needs command and shard as argv lists, rest as a list "
            "of argv lists and files as a list of globs"
        )
    if ci.count(command) != 1:
        raise ProofError(f"{SECTION} {name}: split command {' '.join(command)} is not once in ci")
    if SHARD not in shard:
        raise ProofError(f'{SECTION} {name}: split shard needs the argument "{SHARD}"')
    return Split(command, shard, rest, files)


def _repair(name: str, entry: object) -> Repair:
    table = entry if isinstance(entry, dict) else {}
    command, refusal = (str(table.get(key, "")).strip() for key in ("command", "refusal"))
    removed, run = _argv(table.get("removed")), _argvs(table.get("run"))
    known = set(table) == {"command", "refusal", "removed", "run"}
    if not (known and command and refusal and removed and run):
        raise ProofError(
            f"{SECTION} {name}: hook_repair needs command and refusal as text, removed as a list "
            "of files and run as a list of argv lists"
        )
    return Repair(command, refusal, removed, run)


def consumers(repo_root: Path) -> list[Consumer]:
    path = repo_root / CONFIG_FILE
    if not path.is_file():
        return []
    table = tomllib.loads(path.read_text(encoding="utf-8")).get("release", {})
    found = []
    for entry in table.get("consumers", []):
        name, ci = entry.get("name"), _argvs(entry.get("ci", []))
        if not isinstance(name, str) or not name or "/" in name or name.startswith("."):
            raise ProofError(f"{SECTION} needs a plain name, got {name!r}")
        if ci is None:
            raise ProofError(f"{SECTION} {name}: ci must be a list of argv lists")
        path = entry.get("path", "")
        if not isinstance(path, str) or Path(path).is_absolute() or ".." in Path(path).parts:
            raise ProofError(f"{SECTION} {name}: path must be relative, inside the root")
        splits = tuple(_split(name, item, ci) for item in entry.get("split", []))
        if len({split.command for split in splits}) != len(splits):
            raise ProofError(f"{SECTION} {name}: two splits name the same command")
        repair = _repair(name, entry["hook_repair"]) if "hook_repair" in entry else None
        found.append(Consumer(name, ci, path, splits, repair))
    return found


def shard_argv(split: Split, shard: str) -> Argv:
    if shard == "1/1":
        return split.command
    return tuple(shard if word == SHARD else word for word in split.shard)


def part(consumer: Consumer, shard: str) -> Consumer:
    try:
        index, total = verify_shard.parse(shard)
    except ValueError:
        raise ProofError(f"--shard {shard!r} is not {verify_shard.FORM}") from None
    if total == 1:
        return consumer
    if not consumer.splits:
        raise ProofError(f"{SECTION} {consumer.name} declares no split, so it runs only whole")
    by_command = {split.command: split for split in consumer.splits}
    whole = [argv for argv in consumer.ci if argv not in by_command]
    whole += [argv for split in consumer.splits for argv in split.rest]
    mine = [argv for position, argv in enumerate(whole) if total - position % total == index]
    sharded = [shard_argv(by_command[argv], shard) for argv in consumer.ci if argv in by_command]
    return replace(consumer, ci=(*mine, *sharded))


def select(listed: list[Consumer], only: tuple[str, ...], shard: str = "") -> list[Consumer]:
    names = {c.name for c in listed}
    if unknown := [name for name in only if name not in names]:
        known = ", ".join(sorted(names))
        raise ProofError(
            f"--only names no consumer {', '.join(unknown)}; {CONFIG_FILE} names {known}"
        )
    kept = [c for c in listed if not only or c.name in only]
    return [part(c, shard) for c in kept] if shard else kept
