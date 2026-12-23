from __future__ import annotations

import json
import re
import shlex
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from guard_positions import Position, positions
from guard_shell import RULES, Outcome, flat, nesting_refusal, refuse
from guard_wrappers import name_of

DG_GIT_VALUE_FLAGS = frozenset({
    *("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--attr-source", "--config-env"),
})
DG_ALIAS_PREFIX = "alias."
DG_STASH_READS = frozenset({"list", "show"})
DG_CLEAN_DRY = re.compile(r"^-[A-Za-z]*n[A-Za-z]*$")
DG_APPROVAL = re.compile(
    r"^BASICLY_APPROVAL=([a-z][a-z0-9]*-[a-z0-9.]+)@(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z)$"
)
DG_APPROVAL_AGE = timedelta(minutes=60)
DG_BREAKS = re.compile(r"[\s;&|(){}`$<>]+")
DG_NEAR = 100
DG_FORCE = frozenset(RULES["force_push"]["flags"])
DG_AFTER = (
    " After an approval, name it as a prefix "
    "of the same command: BASICLY_APPROVAL=<record>@<entry stamp, UTC, under 60 minutes "
    "old> git ...; the use is logged to .basicly/usage/approvals.jsonl. The owner can run "
    "it himself with ! <command>. Reading forms pass: git restore --staged, git stash "
    "list, git stash show, git clean -n."
)
DG_ADVICE = (
    "this discards uncommitted work and is an ask-first item; undo your own edit by "
    "editing the file back, or ask the Orchestrator." + DG_AFTER
)
DG_STASH_ADVICE = (
    "all worktrees of a repository share one list of stashes, so a pop or an apply can take the "
    "entry of another session, and a drop or a clear deletes entries. This is an ask-first item. "
    "To keep unfinished work, commit it on your own branch, or ask the Orchestrator." + DG_AFTER
)
DG_FORCE_ADVICE = (
    "a force-push rewrites a pushed branch and stays with the owner; no approval prefix "
    "passes it. After a rebase, push the new head to a new branch instead and open a pull "
    "request from it. "
    "The owner runs a force-push himself, outside an agent session, in his own terminal "
    "or with ! <command> in his window."
)


DG_UNCLOSED = (
    "a quote or a bracket in it is not closed, so the guard cannot see what runs. Close it, or "
    "give a long text from a file, for example git commit -F <file>."
)

DG_LONG = (
    "it is too long or too deeply nested, so the guard cannot see what runs. Split it into several "
    "commands, or give a long text from a file, for example git commit -F <file>."
)


def dg_alias_words(value: str) -> list[str]:
    try:
        words = shlex.split(value.removeprefix("!"))
    except ValueError:
        words = value.removeprefix("!").split()
    if not value.startswith("!"):
        return words
    return dg_git_words(words) if words and Path(words[0]).name == "git" else []


def dg_git_words(tokens: list[str]) -> list[str]:
    at = 1
    aliases: dict[str, str] = {}
    while at < len(tokens) and tokens[at].startswith("-"):
        if tokens[at] == "-c" and at + 1 < len(tokens):
            key, sep, value = tokens[at + 1].partition("=")
            if sep and key.lower().startswith(DG_ALIAS_PREFIX):
                aliases[key[len(DG_ALIAS_PREFIX) :].lower()] = value
        at += 2 if tokens[at] in DG_GIT_VALUE_FLAGS else 1
    rest = tokens[at:]
    value = aliases.get(rest[0].lower()) if rest else None
    return rest if value is None else [*dg_alias_words(value), *rest[1:]]


def dg_restores_files(args: list[str]) -> bool:
    staged = any(arg in {"--staged", "-S"} for arg in args)
    return not staged or any(arg in {"--worktree", "-W"} for arg in args)


DG_TESTS: dict[str, Callable[[list[str]], bool]] = {
    "checkout": lambda args: "--" in args,
    "restore": dg_restores_files,
    "stash": lambda args: not args or args[0] not in DG_STASH_READS,
    "reset": lambda args: "--hard" in args,
    "clean": lambda args: not any(arg == "--dry-run" or DG_CLEAN_DRY.match(arg) for arg in args),
}
DG_RULES = {name: DG_TESTS[name] for name in RULES["discard"]["subcommands"]}


def dg_forces(words: list[str]) -> bool:
    return (
        bool(words)
        and words[0] == "push"
        and any(
            arg in DG_FORCE
            or arg.startswith("--force-with-lease=")
            or (arg.startswith("-") and not arg.startswith("--") and "f" in arg[1:])
            or (arg.startswith("+") and len(arg) > 1)
            for arg in words[1:]
        )
    )


def dg_run(position: Position) -> list[str]:
    return dg_git_words(position.words) if name_of(position.words[0]) == "git" else []


def dg_force_pushing(found: Sequence[Position]) -> list[str]:
    return [position.shown for position in found if dg_forces(dg_run(position))]


def dg_discards(words: list[str]) -> bool:
    rule = DG_RULES.get(words[0]) if words else None
    return bool(rule and rule(words[1:]))


def dg_approval_of(tokens: list[str], now: datetime) -> str | None:
    for token in tokens:
        match = DG_APPROVAL.match(token)
        if match is None:
            continue
        stamp = match[2] if match[2].count(":") == 2 else match[2].replace("Z", ":00Z")
        try:
            given = datetime.fromisoformat(stamp)
        except ValueError:
            continue
        if timedelta(minutes=-5) <= now - given <= DG_APPROVAL_AGE:
            return f"{match[1]}@{match[2]}"
    return None


def dg_discarding(found: Sequence[Position]) -> list[tuple[str, str | None, list[str]]]:
    moment = datetime.now(UTC)
    discards = []
    logged = set()
    for position in found:
        words = dg_run(position)
        if not dg_discards(words):
            continue
        approval = dg_approval_of(position.assigned, moment)
        if position.added and (approval, words[0]) in logged:
            continue
        if approval is not None:
            logged.add((approval, words[0]))
        discards.append((position.shown, approval, words))
    return discards


def dg_unread(command: str) -> str:
    words = set(DG_BREAKS.split(flat(command).lower()))
    return next((name for name in (*DG_RULES, "push") if name in words), "")


def dg_unseen(command: str, unclosed: bool, cut: bool) -> str:
    if unclosed and (hidden := dg_hidden(command)):
        return f"{hidden!r}: {DG_UNCLOSED}"
    named = dg_unread(command) if cut else ""
    return f"git and {named!r}: {DG_LONG}" if named else ""


def dg_hidden(command: str) -> str:
    words = [word for word in DG_BREAKS.split(flat(command)) if word]
    for index, word in enumerate(words):
        run = dg_git_words(words[index : index + DG_NEAR]) if name_of(word) == "git" else []
        if dg_forces(run) or dg_discards(run):
            return " ".join(["git", *run[:3]])
    return ""


def dg_log(cwd: str, approval: str, command: str) -> bool:
    for folder in [Path(cwd), *Path(cwd).parents]:
        usage = folder / ".basicly" / "usage"
        if (folder / ".basicly").is_dir():
            usage.mkdir(exist_ok=True)
            entry = {
                "at": datetime.now(UTC).isoformat(),
                "approval": approval,
                "command": command,
            }
            with (usage / "approvals.jsonl").open("a", encoding="utf-8") as out:
                out.write(json.dumps(entry) + "\n")
            return True
    return False


def dg_command(payload: dict) -> str | None:
    if str(payload.get("tool_name", "")).lower() != "bash":
        return None
    args = payload.get("tool_input") or {}
    command = args.get("command") if isinstance(args, dict) else None
    return command if isinstance(command, str) else None


def discard_guard_could_fire(payload: dict) -> bool:
    command = dg_command(payload)
    return command is not None and "git" in flat(command.replace("\\\n", "")).lower()


def discard_guard(payload: dict) -> Outcome | None:
    command = dg_command(payload)
    if command is None:
        return None
    if nested := nesting_refusal(command):
        return nested
    held, unclosed, cut = positions(command)
    forced = dg_force_pushing(held)
    found = dg_discarding(held)
    refused = [(segment, words) for segment, approval, words in found if approval is None]
    if forced or refused:
        shown, words = refused[0] if refused else ("", [])
        advice = DG_STASH_ADVICE if words[:1] == ["stash"] else DG_ADVICE
        shown, advice = (forced[0], DG_FORCE_ADVICE) if forced else (shown, advice)
        return refuse(f"discard-guard: refusing {shown!r}: {advice}")
    if unseen := dg_unseen(command, unclosed and not found, cut):
        return refuse(f"discard-guard: refusing a command that holds {unseen}")
    cwd = str(payload.get("cwd") or ".")
    for segment, approval, _words in found:
        if approval is not None and not dg_log(cwd, approval, segment):
            return refuse("discard-guard: cannot log the approval; no .basicly folder")
    return None
