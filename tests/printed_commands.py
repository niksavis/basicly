from __future__ import annotations

import ast
import re
import shlex
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[1]
KIT_DIR = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"
PACKAGES = REPO_ROOT / "packages"
README = PACKAGES / "basicly-tracker" / "README.md"
TOOL = (
    r"(?:basicly-tracker|python3 \S+\.(?:py|pyz)|"
    r"\{(?:typed|command|runner|SCRIPT|cli|kit_cli\(\)|holders\.kit_cli\(\)|"
    r"_runner\(install\)|skill\.command)\})"
)
PLACEHOLDER = r"\{[^{}]*\}|<[a-z][a-z -]*>|[A-Z][A-Z-]+"
ARGUMENT = rf"(?:--[a-z][a-z-]*|{PLACEHOLDER}|\d+)"
OTHER_TOOLS = frozenset({"basicly", "bd", "br", "git", "uv"})
NOT_COMMANDS = frozenset({("board.py", "status {name}")})


class Printed(NamedTuple):
    command: str
    source: str
    vault_only: bool


def _shown(node: ast.expr, named: Mapping[str, str]) -> str:
    if isinstance(node, ast.FormattedValue):
        node = node.value
    if isinstance(node, ast.Constant):
        return str(node.value)
    source = ast.unparse(node)
    return named.get(source, f"{{{source}}}")


def flattened(node: ast.AST, named: Mapping[str, str]) -> str | None:
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(_shown(part, named) for part in node.values)
    return None


def _constants(tree: ast.Module) -> dict[str, str]:
    named: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            text = flattened(node.value, named)
            if text is not None:
                named[node.targets[0].id] = text
    return named


def _joined(call: ast.Call, named: Mapping[str, str]) -> str | None:
    if ast.unparse(call.func) != "shlex.join" or not isinstance(call.args[0], ast.List):
        return None
    return " ".join(_shown(one, named) for one in call.args[0].elts)


def in_text(text: str, verbs: frozenset[str]) -> Iterator[str]:
    verb = "|".join(sorted(verbs, key=len, reverse=True))
    for span in re.finditer(r"((?:\b[Rr]un|with|[Tt]hen|kit's) )?`([^`]+)`", text):
        command = span.group(2)
        first = command.split()[0]
        if re.fullmatch(r"(?:\{[^{}]*\} ?)+", command) or first in OTHER_TOOLS:
            continue
        known = re.match(rf"(?:{verb}) ", command) or re.match(rf"{TOOL} ", command)
        told = span.group(1) or " --" in command
        if known or (told and re.fullmatch(r"[a-z][a-z-]+(?: .*)?", command)):
            yield command
    if re.fullmatch(rf"(?:{TOOL} )?(?:{verb})(?: {ARGUMENT})+", text) or re.match(
        rf"{TOOL} (?:{verb}) ", text
    ):
        yield text
        return
    for found in re.finditer(
        rf"(?:\b[Rr]un|then:?|:) ((?:{TOOL} )?(?:{verb})(?: {ARGUMENT})+)", text
    ):
        yield found.group(1)
    for found in re.finditer(rf"\b(?:[Rr]un|use) ((?:{TOOL} )?(?:{verb}))(?=[,;.]| and |$)", text):
        yield found.group(1)


def _next_values(tree: ast.AST, named: Mapping[str, str]) -> Iterator[tuple[int, str]]:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        for key, value in zip(node.keys, node.values, strict=True):
            if not isinstance(key, ast.Constant) or key.value != "next":
                continue
            branches = [value]
            if isinstance(value, ast.IfExp):
                branches = [value.body, value.orelse]
            elif isinstance(value, ast.List):
                branches = value.elts
            for branch in branches:
                text = flattened(branch, named)
                if text and not text.startswith("{"):
                    yield branch.lineno, text.rpartition(": ")[2]


def in_source(source: str, name: str, verbs: frozenset[str]) -> Iterator[Printed]:
    tree = ast.parse(source)
    named = _constants(tree)
    parts = {
        id(part)
        for node in ast.walk(tree)
        if isinstance(node, ast.JoinedStr)
        for part in node.values
    }
    found = list(_next_values(tree, named))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and (joined := _joined(node, named)):
            found.append((node.lineno, joined))
        text = None if id(node) in parts else flattened(node, named)
        if text:
            found += [(getattr(node, "lineno", 0), command) for command in in_text(text, verbs)]
    for line, command in dict.fromkeys(found):
        if (name, command) in NOT_COMMANDS:
            continue
        only = name.startswith("vault_") and "--vault" not in command and "migrate" not in command
        yield Printed(command, f"{name}:{line}", only)


def built_at_run_time(source: str) -> set[str]:
    return {
        function.name
        for function in ast.walk(ast.parse(source))
        if isinstance(function, ast.FunctionDef)
        for call in ast.walk(function)
        if isinstance(call, ast.Call)
        and ast.unparse(call.func) == "shlex.join"
        and not isinstance(call.args[0], ast.List)
    }


def sources() -> tuple[Path, ...]:
    package = PACKAGES / "basicly-tracker" / "basicly_tracker" / "__init__.py"
    return (*sorted(KIT_DIR.glob("*.py")), *sorted(PACKAGES.glob("kit_*.py")), package)


def from_sources(verbs: frozenset[str]) -> list[Printed]:
    return [
        printed
        for path in sources()
        for printed in in_source(path.read_text(encoding="utf-8"), path.name, verbs)
    ]


def from_readme() -> list[Printed]:
    text = README.read_text(encoding="utf-8")
    found = []
    for block in re.finditer(r"```sh\n(.*?)```", text, re.DOTALL):
        start = text.count("\n", 0, block.start(1)) + 1
        for at, command in shell_commands(block.group(1)):
            if not command.startswith(("uv tool install", "git ")):
                found.append(Printed(command, f"README.md:{start + at}", False))
    return found


def shell_commands(block: str) -> list[tuple[int, str]]:
    commands, pending, first = [], "", 0
    for at, line in enumerate(block.splitlines()):
        if not pending:
            if not line:
                continue
            first = at
        if line.endswith("\\"):
            pending += line[:-1]
            continue
        pending += line
        try:
            shlex.split(pending)
        except ValueError:
            pending += "\n"
            continue
        commands.append((first, pending))
        pending = ""
    assert not pending, f"unclosed quote in a shell block: {pending}"
    return commands
