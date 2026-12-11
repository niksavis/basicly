from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess  # nosec B404
import sys
import tomllib
from pathlib import Path
from typing import NamedTuple

import pytest

from tests import printed_commands
from tests.printed_commands import PACKAGES, Printed
from tests.test_kit_tracker_docs import cli

PACKAGE = PACKAGES / "basicly-tracker"
PACKAGE_VERBS = frozenset({
    "agent",
    "bootstrap",
    "bundle",
    "init",
    "mcp",
    "mcp-config",
    "plugin",
    "serve",
    "uninstall",
})
VERBS = PACKAGE_VERBS | set(cli.command_names()) | set(cli.vault_arguments.FORMS)
LEDGER = ".basicly/ledger"
MAIN = "import sys; from basicly_tracker import main; sys.exit(main())"
ENGINE = "import sys; from basicly.cli import main; sys.exit(main())"
CLIENT = "import sys"
FROZEN_FSCK = "python3 .basicly/core/kit/tracker/cli.py fsck --vault {vault}"
SECONDS = 120
COVERED_BY_BUILT = {"next_commands", "ledger_form"}
RUNS_NO_TRACKER_COMMAND = {"require_runtime", "_script"}
KNOWN = {
    ("ledger", "basicly-tracker claim RECORD-ID"): "basicly-bi81emt.5",
    ("ledger", 'basicly-tracker comment RECORD-ID --text "What changed"'): "basicly-bi81emt.5",
    ("ledger", "basicly-tracker sync"): "basicly-bi81emt.5",
    ("ledger", "basicly-tracker status"): "basicly-bi81emt.6",
    ("vault", "basicly-tracker status"): "basicly-bi81emt.6",
    ("vault", "status"): "basicly-bi81emt.6",
    ("vault", "compact {ledger}"): "basicly-bi81emt.17",
    ("vault", "compact {within}"): "basicly-bi81emt.17",
    ("vault", "{runner} import {ledger} {path} --from {source}"): "basicly-bi81emt.17",
    ("ledger", "fsck --vault URL"): "basicly-bi81emt.18",
    ("ledger", "fsck --repair --vault {clone.url}"): "basicly-bi81emt.18",
    ("ledger", "fsck --repair --vault {ask.clone.url}"): "basicly-bi81emt.18",
    ("ledger", "compact"): "basicly-bi81emt.19",
    ("vault", "compact"): "basicly-bi81emt.19",
    ("ledger", FROZEN_FSCK): "basicly-bi81emt.19",
    ("vault", FROZEN_FSCK): "basicly-bi81emt.19",
}


def _built() -> list[Printed]:
    checks = cli.commands.closing.evidence_checks
    steps = checks.next_commands("{record}", ("review", "confirm", "close"))
    steps = re.sub(r"python3 \S+/cli\.py", "basicly-tracker", steps)
    found = [
        Printed(one, "evidence_checks.py:next_commands", False)
        for one in steps.removeprefix("next: ").split(", then ")
    ]
    for verb in sorted(cli.vault_refusal.REFUSED_FORMS | {"claim", "comment", "unassign"}):
        text = cli.vault_refusal.ledger_form(verb, "{record}", LEDGER, "What changed")
        source = f"vault_refusal.py:ledger_form {verb}"
        found += [Printed(one, source, True) for one in re.findall(r"`([^`]+)`", text)]
    return found


def _cases() -> list:
    held: dict[tuple[str, str], list[str]] = {}
    for one in (*printed_commands.from_sources(VERBS), *printed_commands.from_readme(), *_built()):
        for place in ("vault",) if one.vault_only else ("ledger", "vault"):
            held.setdefault((place, one.command), []).append(one.source)
    return [
        pytest.param(
            place,
            command,
            tuple(where),
            id=f"{place}:{where[0]}:{command[:50]}",
            marks=[
                pytest.mark.xfail(reason=KNOWN[place, command], raises=AssertionError, strict=True)
            ]
            if (place, command) in KNOWN
            else [],
        )
        for (place, command), where in held.items()
    ]


class World(NamedTuple):
    code: Path
    vault: str
    record: str
    env: dict[str, str]


def _run(world: World, argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603
        argv,
        cwd=cwd,
        env=world.env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=SECONDS,
    )


def _tracker(world: World, *argv: str) -> str:
    done = _run(world, [sys.executable, "-c", MAIN, *argv], world.code)
    assert done.returncode == 0, (argv, done.stdout, done.stderr)
    return done.stdout


@pytest.fixture(scope="module")
def package(tmp_path_factory: pytest.TempPathFactory) -> Path:
    site = tmp_path_factory.mktemp("site")
    settings = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))
    wheel = settings["tool"]["hatch"]["build"]["targets"]["wheel"]
    skip = shutil.ignore_patterns("__pycache__")
    for name in wheel["packages"]:
        shutil.copytree(PACKAGE / name, site / name, ignore=skip)
    for source, target in wheel["force-include"].items():
        path = PACKAGE / source
        if path.is_dir():
            shutil.copytree(path, site / target, ignore=skip)
        else:
            shutil.copy2(path, site / target)
    return site


def _installed_for_the_user(folder: Path) -> None:
    folder.mkdir()
    run = f'"{sys.executable}" -c "{MAIN}"'
    launchers = {"": f'#!/bin/sh\nexec {run} "$@"\n', ".cmd": f"@{run} %*\n"}
    for suffix, text in launchers.items():
        launcher = folder / f"basicly-tracker{suffix}"
        launcher.write_text(text, encoding="utf-8")
        launcher.chmod(0o755)


def _world(root: Path, package: Path, *, vault: bool) -> World:
    code, home, bare = root / "code", root / "home", root / "vault.git"
    home.mkdir()
    (root / "state").mkdir()
    (code / ".beads").mkdir(parents=True)
    (code / ".beads" / "issues.jsonl").write_text("", encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        PYTHONPATH=str(package),
        PYTHONDONTWRITEBYTECODE="1",
        BASICLY_TRACKER_STATE=str(root / "state"),
        BASICLY_TRACKER_SESSION="consumer",
        BASICLY_TRACKER_EPHEMERAL="1",
        BASICLY_HOLDER="consumer",
    )
    _installed_for_the_user(root / "bin")
    env["PATH"] = os.pathsep.join((str(root / "bin"), env["PATH"]))
    world = World(code, str(bare), "", env)
    made = ["git", "init", "--bare", "-q", "-b", "main", str(bare)]
    for argv in (["git", "init", "-q", str(code)], made):
        assert _run(world, argv, root).returncode == 0
    if vault:
        _tracker(world, "vault-init", "--vault", str(bare), "--prefix", "demo", "--yes")
    else:
        (code / LEDGER).mkdir(parents=True)
    seeded = _tracker(
        world,
        "create",
        LEDGER,
        *("--prefix", "demo", "--title", "Seed", "--field", "size=small"),
        *("--field", "issue_type=task", "--description", "## Context\n\nA consumer needs a task."),
        *("--acceptance", "When a command is printed, the command shall run."),
    )
    return world._replace(record=json.loads(seeded)["record"])


@pytest.fixture(scope="module")
def worlds(tmp_path_factory: pytest.TempPathFactory, package: Path) -> dict[str, World]:
    return {
        place: _world(tmp_path_factory.mktemp(place), package, vault=place == "vault")
        for place in ("ledger", "vault")
    }


def _values(world: World) -> dict[str, str]:
    groups = {
        world.vault: "URL ADDRESS GIT-ADDRESS VAULT-ADDRESS {vault} {url} {args.vault} "
        "{clone.url} {ask.clone.url}",
        world.record: "RECORD-ID <record> {record} {draft.record} {args.record} {target}",
        LEDGER: "LEDGER DIRECTORY <ledger> {directory} {ledger} {shown} {ledger.as_posix()} "
        "{directory.as_posix()} {within} "
        "{vault_pending.typed_ledger(directory)} "
        "{Path(directory).as_posix()} {ledger_freeze.LEDGER.as_posix()}",
        "demo": "NAME PREFIX PROJECT-PREFIX EXISTING-SESSION {name} {prefix} "
        "{config.prefix} {session}",
        "claim": "{verb} {args.command}",
        "beads": "{source}",
        ".beads/issues.jsonl": "{path}",
        "{}": "<json>",
        str(world.code): "$PWD",
    }
    return {name: value for value, names in groups.items() for name in names.split()}


def _argv(command: str, world: World) -> list[str]:
    command = re.sub(r"^uvx .* (basicly-tracker|\{command\})(?= |$)", "basicly-tracker", command)
    command = command.replace("{*named}", "").replace("Path(directory)", "directory")
    tool = re.match(r"\{[^{}]+\} ", command)
    if tool and not command.startswith(("{verb}", "{args.command}")):
        command = f"basicly-tracker {command[tool.end() :]}"
    values = _values(world)
    argv = [values.get(word, word) for word in shlex.split(command)]
    unknown = [word for word in argv if re.fullmatch(r"\{[^{}\"]+\}|<[a-z].*>", word)]
    assert not unknown, f"{unknown} in {command!r} needs a value in _values"
    if "--" in argv:
        client = argv.index("--") + 1
        argv[client : client + 1] = [sys.executable, "-c", CLIENT]
    if argv[0] == "python3":
        return [sys.executable, *argv[1:]]
    if argv[0] == "basicly":
        return [sys.executable, "-c", ENGINE, *argv[1:]]
    return [sys.executable, "-c", MAIN, *argv[argv[0] == "basicly-tracker" :]]


def fault(done: subprocess.CompletedProcess[str]) -> str:
    told = done.stderr + done.stdout
    if "Traceback (most recent call last)" in told:
        return f"a traceback: {told[-400:]}"
    if done.returncode == 2 and not done.stdout.startswith("{"):
        return f"a parser error: {told[-400:]}"
    return f"a wrong report: {told}" if "not installed at" in told else ""


def _served(world: World, argv: list[str]) -> subprocess.CompletedProcess[str]:
    with subprocess.Popen(  # nosec B603
        [*argv, "--port", "0"],
        cwd=world.code,
        env=world.env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
    ) as server:
        assert server.stdout is not None
        first = server.stdout.readline()
        if first.startswith("board: http"):
            server.terminate()
            return subprocess.CompletedProcess(argv, 0, first, "")
        rest = server.stdout.read()
    return subprocess.CompletedProcess(argv, server.returncode, first + rest, "")


def _harness_files(world: World, command: str) -> None:
    if ".basicly/core/kit/" in command:
        kit = Path(world.env["PYTHONPATH"]) / "basicly_tracker" / "kit"
        shutil.copytree(kit, world.code / ".basicly" / "core" / "kit" / "tracker")
    if ".basicly/tracker.pyz" in command:
        _tracker(world, "bundle", "--out", ".basicly/tracker.pyz")


@pytest.mark.parametrize(("place", "command", "sources"), _cases())
def test_every_command_the_kit_prints_runs(
    place: str, command: str, sources: tuple[str, ...], worlds: dict[str, World], tmp_path: Path
) -> None:
    world = worlds[place]
    code = tmp_path / "code"
    shutil.copytree(world.code, code)
    state = shutil.copytree(world.env["BASICLY_TRACKER_STATE"], tmp_path / "state")
    world = world._replace(code=code, env={**world.env, "BASICLY_TRACKER_STATE": str(state)})
    if place == "ledger":
        world = world._replace(vault=str(shutil.copytree(world.vault, tmp_path / "vault.git")))
    if sources[0].startswith("README.md"):
        _harness_files(world, command)
    argv = _argv(command, world)

    done = _served(world, argv) if "serve" in argv else _run(world, argv, code)

    found = fault(done)
    assert not found, f"`{command}` from {', '.join(sources)} fails in a {place}: {found}"


@pytest.mark.parametrize(
    ("argv", "told"),
    [
        (["claim", "--nope"], "a parser error"),
        (["no-such-verb"], "a parser error"),
        ([], "a traceback"),
    ],
)
def test_a_command_that_breaks_is_a_fault(
    argv: list[str], told: str, worlds: dict[str, World]
) -> None:
    program = MAIN if argv else "raise ValueError"
    done = _run(worlds["ledger"], [sys.executable, "-c", program, *argv], worlds["ledger"].code)

    assert fault(done).startswith(told)


@pytest.mark.parametrize(
    "command", ["claim {record} --wait", "share --vault", "basicly-tracker no-such-verb"]
)
def test_a_new_printed_command_is_collected_with_its_place(command: str) -> None:
    source = f'def refuse(record):\n    return f"held by another, or `{command}` in the vault"\n'

    found = list(printed_commands.in_source(source, "new.py", frozenset(VERBS)))

    assert found == [Printed(command, "new.py:2", False)]


def test_a_readme_command_over_several_lines_is_one_command() -> None:
    block = 'one --a \\\n  --b "first\nsecond"\n\ntwo\n'

    found = printed_commands.shell_commands(block)

    assert found == [(0, 'one --a   --b "first\nsecond"'), (4, "two")]


def test_every_command_built_at_run_time_has_a_case() -> None:
    built = {
        name
        for path in printed_commands.sources()
        for name in printed_commands.built_at_run_time(path.read_text(encoding="utf-8"))
    }

    assert built == COVERED_BY_BUILT | RUNS_NO_TRACKER_COMMAND


def test_a_next_step_in_a_vault_names_the_project_ledger(package: Path, tmp_path: Path) -> None:
    world = _world(tmp_path, package, vault=True)

    shown = json.loads(_tracker(world, "refine-sheet", LEDGER))

    assert shown["next"] == f"ready {LEDGER}"
    assert json.loads(_tracker(world, *shlex.split(shown["next"])))["count"] == 1


def test_the_remedy_for_another_pinned_version_unlocks_the_ledger(
    worlds: dict[str, World], tmp_path: Path
) -> None:
    code = shutil.copytree(worlds["ledger"].code, tmp_path / "code")
    world = worlds["ledger"]._replace(code=code)
    (code / LEDGER / ".kit-version").write_text("0.1.0\n", encoding="utf-8")
    refused = json.loads(_run(world, [sys.executable, "-c", MAIN, "ready", LEDGER], code).stdout)

    remedy = re.findall(r"`basicly-tracker ([^`]+)`", refused["refused"])
    for command in remedy:
        _run(world, [sys.executable, "-c", MAIN, *shlex.split(command)], code)

    assert remedy
    assert json.loads(_tracker(world, "ready", LEDGER))["count"] == 1
