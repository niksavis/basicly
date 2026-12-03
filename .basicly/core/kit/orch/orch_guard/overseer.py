from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

import runner
from orch_state import store

from orch_guard import shell
from orch_guard.places import housed, is_repository, repository

ROLE = "overseer"
BLOCK = 2
WRITE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell", "Monitor"})
OTHER_TOOLS = frozenset({
    "CronCreate",
    "CronDelete",
    "CronList",
    "Glob",
    "Grep",
    "ListAgents",
    "Poll",
    "REPL",
    "Read",
    "ScheduleWakeup",
    "SendMessage",
    "Skill",
    "TaskCreate",
    "TaskGet",
    "TaskList",
    "TaskOutput",
    "TaskStop",
    "TaskUpdate",
    "TodoWrite",
    "ToolSearch",
    "WebFetch",
    "WebSearch",
})
LANE_PREFIX = "overseer-"
LANE_NAME = re.compile(r"overseer-[a-z0-9][a-z0-9-]*")
STATE_FILES = ("memory.md", "state.json")
FOLDERS = ("docs/", "changelog.d/")
REFERENCE = re.compile(r"(?:\.basicly/core|\.claude|\.agents)/skills/[^/]+/references/.+")
PROTECTED_REFERENCE = re.compile(r".*/skills/orchestration/references/overseer\.md", re.IGNORECASE)
TEST = re.compile(r"tests/(?:.+/)?test_[^/]+\.py")
KINDS = (
    "skill reference files except the one of the Overseer, docs/, changelog fragments, "
    "new test files and added lines in existing ones"
)
PLAIN = frozenset({
    "basename",
    "cat",
    "cut",
    "diff",
    "dirname",
    "echo",
    "grep",
    "head",
    "jq",
    "ls",
    "printf",
    "pwd",
    "realpath",
    "stat",
    "tail",
    "tr",
    "true",
    "wc",
})
RUNS_A_PROGRAM = ("--pre", "--hostname-bin")
GIT_READS = frozenset({
    "blame",
    "cat-file",
    "describe",
    "diff",
    "log",
    "ls-files",
    "ls-tree",
    "merge-base",
    "rev-list",
    "rev-parse",
    "shortlog",
    "show",
    "status",
})
GIT_WRITES_A_FILE = ("--ou", "--op", "--ext", "--te", "-O")
GIT_LISTS = {
    "branch": frozenset({"--list", "--show-current", "-a", "-r", "-v", "-vv"}),
    "fetch": frozenset({"-q", "--quiet", "origin"}),
    "worktree": frozenset({"list", "--porcelain"}),
}
GH_READS = frozenset({("run", "list"), ("run", "view"), ("pr", "list"), ("pr", "view")})
ORCH_READS = frozenset({"brief", "doctor", "pace", "report", "state", "status"})
ORCH_SEAT = frozenset({"check", "release", "sleep"})
TRACKER_READS = frozenset({"blocked", "items", "list", "ready", "show", "stats"})
TRACKER_WRITES = frozenset({
    "child",
    "claim",
    "close",
    "comment",
    "confirm",
    "create",
    "dep",
    "mark-ready",
    "review",
    "unassign",
    "update",
})
TRACKER_CLI = ".basicly/core/kit/tracker/cli.py"
LEDGER = ".basicly/ledger"
CHECKS = frozenset({
    "agents-check",
    "build",
    "check",
    "hooks-check",
    "permissions-check",
    "skills-build",
    "skills-check",
    "styles-check",
})
STAGED = ["verify", "--mode", "staged", "--affected"]
DECISION = "[decision"
CONSOLE_TIERS = frozenset({"cheap", "deep", "research"})
ORDERS = (
    "overseer guard: the Overseer never decides and never sends an order. "
    "Draft the text and send it to the orchestrator session."
)
COMPLEX = (
    "overseer guard: this command is not simple enough to check. Use plain words and quoted "
    "text, joined by &&, ||, ; or |, with no redirect, variable, glob or substitution. "
    "Write files with the Edit and Write tools."
)


def fail_closed(_kind: type[BaseException], error: BaseException, _trace: object) -> None:
    print(
        f"overseer guard: the check failed ({type(error).__name__}), so the call is refused. "
        "Report it to the orchestrator.",
        file=sys.stderr,
        flush=True,
    )
    os._exit(BLOCK)


def lane(path: Path) -> Path | None:
    found = repository(path)
    if found is None or not (found / ".git").is_file():
        return None
    own = LANE_NAME.fullmatch(found.name) is not None and found.parent.name.endswith(".worktrees")
    return found if own else None


def allowed_path(name: str) -> bool:
    if PROTECTED_REFERENCE.fullmatch(name):
        return False
    return name.startswith(FOLDERS) or any(
        kind.fullmatch(name) is not None for kind in (REFERENCE, TEST)
    )


def _after(tool: object, tool_input: dict[str, object], before: str) -> str | None:
    if tool == "Write":
        return str(tool_input.get("content", ""))
    if tool != "Edit" or not tool_input.get("old_string"):
        return None
    count = -1 if tool_input.get("replace_all") else 1
    return before.replace(str(tool_input["old_string"]), str(tool_input.get("new_string")), count)


def _keeps_lines(before: str, after: str | None) -> bool:
    if after is None:
        return False
    rest = iter(after.splitlines())
    return all(line in rest for line in before.splitlines())


def _state_file(path: Path, cwd: Path, environ: dict[str, str]) -> bool:
    root = store.find(cwd, environ)
    if root is None:
        return False
    own = root.parent.resolve() / ".basicly-local" / "overseer"
    return path in {own / name for name in STATE_FILES}


def write_refusal(event: dict[str, object], environ: dict[str, str]) -> str | None:
    tool_input, cwd = event["tool_input"], Path(str(event["cwd"]))
    if not isinstance(tool_input, dict):
        raise TypeError("tool_input")
    path = (cwd / str(tool_input.get("file_path") or tool_input["notebook_path"])).resolve()
    if _state_file(path, cwd, environ):
        return None
    home = lane(path.parent)
    if home is None:
        return (
            f"overseer guard: {path} is outside your lane. Make a lane with "
            f"`basicly worktree create {LANE_PREFIX}NAME` and write there, or file a record."
        )
    name = path.relative_to(home.resolve()).as_posix()
    if not allowed_path(name):
        return (
            f"overseer guard: {name} is not yours to change. You may change {KINDS}. File a record."
        )
    if TEST.fullmatch(name) and path.exists():
        before = path.read_text(encoding="utf-8")
        if not _keeps_lines(before, _after(event.get("tool_name"), tool_input, before)):
            return f"overseer guard: {name} exists, so you may only add lines to it."
    return None


def _commit(args: list[str], here: Path) -> str | None:
    quiet = [arg for arg in args if arg not in {"-q", "--quiet"}]
    names = quiet[3:]
    if quiet[:1] != ["-m"] or quiet[2:3] != ["--"] or not names or not is_repository(here):
        return (
            "overseer guard: name each file of the commit, from the top folder of your lane. "
            "Run: git commit -m 'MESSAGE' -- FILE"
        )
    for name in names:
        literal = not set(name) & set("*?[:\\") and ".." not in name.split("/")
        if not literal or str(PurePosixPath(name)) != name or not allowed_path(name):
            return f"overseer guard: {name} is not yours to commit. You may change {KINDS}."
    return None


def _git(args: list[str], here: Path, alone: bool) -> str | None:
    if args[:1] == ["-C"] and len(args) > 1:
        here, args = (here / args[1]).resolve(), args[2:]
    verb, rest = (args[0], args[1:]) if args else ("", [])
    if verb in GIT_READS and not any(arg.startswith(GIT_WRITES_A_FILE) for arg in rest):
        return None
    if verb in GIT_LISTS and rest and set(rest) <= GIT_LISTS[verb]:
        return None
    home = lane(here)
    adds = verb == "add" and all(arg == "-A" or not arg.startswith("-") for arg in rest)
    if home is not None and adds:
        return None
    if home is not None and verb == "commit" and alone:
        return _commit(rest, here)
    if verb == "commit":
        return "overseer guard: run git commit alone, in your lane, after git add in its own call."
    return f"overseer guard: git {verb} is not allowed here."


def _tracker(args: list[str], here: Path) -> bool:
    if len(args) < 2 or args[1] != LEDGER or any(arg.startswith("--vault") for arg in args):
        return False
    if any(DECISION in arg.lower() for arg in args):
        return False
    own = lane(here) is not None or housed(here) is None
    return args[0] in TRACKER_READS or (args[0] in TRACKER_WRITES and own)


def _basicly(args: list[str], here: Path) -> bool:
    if args[:1] == ["tracker"]:
        return args[1:2] != [] and args[1] in TRACKER_READS
    if args[:1] == ["worktree"] and len(args) == 3:
        return args[1] in {"create", "cleanup"} and LANE_NAME.fullmatch(args[2]) is not None
    return lane(here) is not None and (args == STAGED or (len(args) == 1 and args[0] in CHECKS))


def _allowed(words: list[str], here: Path) -> bool:
    head, args = words[0], words[1:]
    if head == "uv" and args[:1] == ["run"] and lane(here) is not None:
        return args[1:2] == ["basicly"] and _basicly(args[2:], here)
    checks = {
        "rg": lambda: not any(arg.startswith(RUNS_A_PROGRAM) for arg in args),
        "gh": lambda: tuple(args[:2]) in GH_READS,
        "orch": lambda: (
            (args[:1] == ["overseer"] and set(args[1:2]) <= ORCH_SEAT)
            or (args != [] and args[0] in ORCH_READS)
        ),
        "basicly": lambda: _basicly(args, here),
        "python3": lambda: (
            args[:1] == [TRACKER_CLI] and is_repository(here) and _tracker(args[1:], here)
        ),
        "claude-console": lambda: len(args) == 2 and args[0] in CONSOLE_TIERS,
    }
    return head in PLAIN or (head in checks and checks[head]())


def _part_refusal(words: list[str], here: Path, alone: bool) -> str | None:
    if words[0] == "git":
        return _git(words[1:], here, alone)
    if words[0] == "orch" and words[1:2] in (["decide"], ["approve"], ["send"]):
        return ORDERS
    if _allowed(words, here):
        return None
    return (
        f"overseer guard: `{' '.join(words[:3])}` is not on the list of commands that the "
        "Overseer may run here. Use a read command, or work in your own lane."
    )


def shell_refusal(event: dict[str, object]) -> str | None:
    tool_input, here = event["tool_input"], Path(str(event["cwd"])).resolve()
    if event.get("tool_name") != "Bash" or not isinstance(tool_input, dict):
        return "overseer guard: the Overseer runs shell commands only with the Bash tool."
    parts = shell.segments(str(tool_input["command"]))
    if parts is None or not all(part.words for part in parts):
        return COMPLEX
    if parts[0].words[0] == "cd":
        here = (here / parts[0].words[-1]).resolve()
        moves = len(parts) > 1 and parts[1].before == "&&" and here.is_dir()
        if len(parts[0].words) != 2 or not moves:
            return COMPLEX
        parts = parts[1:]
    found = (_part_refusal(part.words, here, len(parts) == 1) for part in parts)
    return next((refused for refused in found if refused is not None), None)


def refusal(event: dict[str, object], environ: dict[str, str]) -> str | None:
    tool = event.get("tool_name")
    if tool in SHELL_TOOLS:
        return shell_refusal(event)
    if tool in WRITE_TOOLS:
        return write_refusal(event, environ)
    if tool not in OTHER_TOOLS:
        return (
            f"overseer guard: the Overseer does not use the tool {tool}. "
            "Ask the orchestrator to have a worker do it."
        )
    return None


def main() -> int:
    sys.excepthook = fail_closed
    event = json.loads(sys.stdin.read())
    message = refusal(event, runner.environ())
    if message is None:
        return 0
    print(message, file=sys.stderr)
    return BLOCK
