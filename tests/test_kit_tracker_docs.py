from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.tracker_process_fixture import review_payload

REPO_ROOT = Path(__file__).resolve().parent.parent
KIT_DIR = REPO_ROOT / ".basicly" / "core" / "kit" / "tracker"
PACKAGE = REPO_ROOT / "packages" / "basicly-tracker"
DOCUMENTS = (
    KIT_DIR / "GUIDANCE.md",
    KIT_DIR / "INSTRUCTION.md",
    KIT_DIR / "REFERENCE.md",
    KIT_DIR / "SPEC.md",
    PACKAGE / "README.md",
)
ENTRY = "python3 .basicly/kit/tracker/cli.py "
FIRST = frozenset({"<id>", "<parent-id>", "acme-a1b2", "RECORD-ID"})
SECOND = frozenset({"<the-id-it-waits-on>", "acme-c3d4"})
REFUSING = frozenset({"dor"})
REFUSED_ON_A_FRESH_LEDGER = {
    "apply-sheet": "no sheet at",
    "resolve": "no unresolved conflict",
    "undep": "nothing to retract",
    "reparent": "has no parent to move from",
    "sync": "mirrors no other tracker",
    "search --project": "no vault is configured here",
    "vault-check": "vault-check could not read",
    "vault-show": "vault-check could not read",
    "fetch --vault": "is neither a local repository folder",
    "comment --vault": "is neither a local repository folder",
    "sync --vault": "is neither a local repository folder",
    "fsck --vault": "is neither a local repository folder",
    "reclone --vault": "is neither a local repository folder",
    "status --vault": "is neither a local repository folder",
    "hook --vault": "is neither a local repository folder",
    "claim --vault": "is neither a local repository folder",
    "commit-msg --vault": "is neither a local repository folder",
}
LEFT_BEHIND = frozenset({".basicly", ".git", ".gitattributes", ".gitignore", ".agents", ".claude"})
LEFT_BEHIND |= {"issues.jsonl", "tracker-board.html"}


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


installer = _load(REPO_ROOT / "packages" / "kit_installer.py", "kit_installer_docs")
cli = _load(KIT_DIR / "cli.py", "tracker_cli_docs")


def _commands(document: Path) -> list[str]:
    text = re.sub(r"\\\n\s*", " ", document.read_text(encoding="utf-8"))
    found = []
    for line in text.splitlines():
        stripped = line.strip().removeprefix("$ ")
        if stripped.startswith(ENTRY):
            found.append(stripped[len(ENTRY) :])
    return found


DOCUMENTED = [
    pytest.param(command, id=f"{document.name}:{command[:40]}")
    for document in DOCUMENTS
    for command in _commands(document)
]


def _consumer(tmp_path: Path, *, vault: bool = False) -> Path:
    tmp_path.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)  # nosec B603 B607
    subprocess.run(  # nosec B603 B607
        ["git", "-C", str(tmp_path), "config", "user.name", "Docs Reader"], check=True
    )
    subprocess.run(  # nosec B603 B607
        ["git", "-C", str(tmp_path), "config", "basicly.holder", "docs-reader"],
        check=True,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )
    if vault:
        shutil.copytree(KIT_DIR, tmp_path / ".basicly/kit/tracker")
        bare = tmp_path.parent / "vault.git"
        subprocess.run(  # nosec B603 B607
            ["git", "init", "--bare", "-q", "-b", "main", str(bare)], check=True
        )
        initialized = _run(
            tmp_path, ["vault-init", "--vault", str(bare), "--prefix", "acme", "--yes"]
        )
        assert initialized.returncode == 0, initialized.stdout + initialized.stderr
        return tmp_path
    kit = installer.Kit(
        command="basicly-tracker",
        name="tracker",
        directory=KIT_DIR,
        module="basicly_tracker_docs_under_test",
        configure_file="install_hook.py",
        configure_args=("--ledger", ".basicly/ledger"),
    )
    sys.modules.pop("basicly_kit_configure_tracker", None)
    assert installer.run(kit, ["init", "--into", str(tmp_path)]) == 0
    (tmp_path / "issues.jsonl").write_text("", encoding="utf-8")
    return tmp_path


def _run(repo: Path, argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603
        [sys.executable, str(repo / ".basicly" / "kit" / "tracker" / "cli.py"), *argv],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def _record(repo: Path) -> str:
    shaped = ["--description", "When a seed is read, I want it shaped, so I can start it."]
    shaped += ["--acceptance", "- [ ] it starts", "--requirements", "- none"]
    made = _run(repo, ["create", ".basicly/ledger", "--prefix", "acme", "--title", "seed", *shaped])
    record = json.loads(made.stdout)["record"]
    assert (
        _run(
            repo,
            [
                "comment",
                ".basicly/ledger",
                record,
                "Agree the seeded criterion and its fixture check.",
            ],
        ).returncode
        == 0
    )
    shown = json.loads(_run(repo, ["show", ".basicly/ledger", record]).stdout)
    payload = review_payload(("it starts",), shown["comment_log"][-1]["seq"])
    assert (
        _run(
            repo, ["review", ".basicly/ledger", record, "--evidence", json.dumps(payload)]
        ).returncode
        == 0
    )
    checks = [
        {
            "criterion": check["criterion"],
            "command": check["command"],
            "result": "The fixture starts.",
            "exit_code": 0,
        }
        for check in payload["checks"]
    ]
    assert (
        _run(
            repo,
            ["confirm", ".basicly/ledger", record, "--evidence", json.dumps({"checks": checks})],
        ).returncode
        == 0
    )
    return record


def _ledger_bytes(repo: Path) -> dict[Path, bytes]:
    return {
        path: path.read_bytes() for path in (repo / ".basicly/ledger").rglob("*") if path.is_file()
    }


def _logs(repo: Path) -> list[Path]:
    ledger = repo / ".basicly/ledger"
    return sorted([*ledger.glob("events-*.jsonl"), *ledger.glob("pending-*.jsonl")])


def _stored_events(repo: Path) -> list[dict]:
    return [
        json.loads(line)
        for path in _logs(repo)
        for line in path.read_bytes().splitlines()
        if line.strip()
    ]


def _seed_documented_loss(repo: Path, argv: list[str]) -> Any:
    args = cli.arguments.parser().parse_args(argv)
    maximum = max(one["seq"] for one in _stored_events(repo) if one["record"] == args.record)
    for number in range(maximum, max(args.sequence) + 1):
        made = _run(
            repo,
            ["comment", args.directory, args.record, f"Documented loss fixture fact {number}"],
        )
        assert made.returncode == 0, made.stdout + made.stderr
    removed = []
    for path in _logs(repo):
        kept = []
        for line in path.read_bytes().splitlines(keepends=True):
            event = json.loads(line)
            if event["record"] == args.record and event["seq"] in args.sequence:
                removed.append(event["seq"])
            else:
                kept.append(line)
        path.write_bytes(b"".join(kept))
    assert sorted(removed) == args.sequence
    return args


def test_the_documented_loss_command_refuses_healthy_history_without_writes(tmp_path: Path) -> None:
    repo = _consumer(tmp_path)
    record = _record(repo)
    examples = [
        command
        for command in _commands(KIT_DIR / "REFERENCE.md")
        if command.startswith("acknowledge-loss ")
    ]
    assert len(examples) == 1
    argv = [record if token == "acme-a1b2" else token for token in shlex.split(examples[0])]
    before = _ledger_bytes(repo)

    done = _run(repo, argv)

    assert done.returncode != 0
    report = json.loads(done.stdout)
    assert "current missing sequences are [], not [9]" in report["refused"]
    assert _ledger_bytes(repo) == before


def test_the_documents_name_commands_at_all() -> None:
    assert len(DOCUMENTED) >= 30


START = [
    "start",
    ".basicly/ledger",
    "--title=Save a row",
    "--why=A row is lost.",
    "--check=When a row is saved, the file shall hold it.",
]


@pytest.mark.parametrize("command", DOCUMENTED)
def test_every_documented_command_runs_on_a_fresh_install(
    command: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tokens = shlex.split(command, comments=True)
    vault = "RECORD-ID" in tokens or tokens in (["sync"], ["fsck"])
    if vault:
        monkeypatch.setenv("BASICLY_TRACKER_STATE", str(tmp_path / "state"))
        monkeypatch.setenv("BASICLY_TRACKER_SESSION", "docs-consumer")
        monkeypatch.setenv("BASICLY_HOLDER", "docs-reader")
        monkeypatch.setenv("BASICLY_TRACKER_EPHEMERAL", "1")
    repo = _consumer(tmp_path / "code" if vault else tmp_path, vault=vault)
    first, second = _record(repo), _record(repo)
    names = {**dict.fromkeys(FIRST, first), **dict.fromkeys(SECOND, second), "<p>": "acme"}
    shown = json.loads(_run(repo, ["show", ".basicly/ledger", first]).stdout)
    saved_review = shown["process"]["review"]
    review = {name: saved_review[name] for name in ("invest", "conversation", "checks")}
    confirmation = {"checks": shown["process"]["confirmation"]["checks"]}
    names.update({
        "<review JSON>": json.dumps(review),
        "<snapshot_identity>": json.loads(
            _run(repo, ["show", ".basicly/ledger", first, "--view", "current"]).stdout
        )["snapshot_identity"],
        "<confirmation JSON>": json.dumps(confirmation),
        "<what shipped, and the evidence>": "The seeded result is confirmed by its fixture check.",
    })
    argv = [names.get(token, token) for token in shlex.split(command, comments=True)]
    if vault and argv[0] == "update":
        claimed = _run(repo, ["claim", first])
        assert claimed.returncode == 0, claimed.stdout + claimed.stderr
    if argv[0] == "mark-ready":
        claimed = _run(repo, ["claim", ".basicly/ledger", first])
        assert claimed.returncode == 0, claimed.stdout + claimed.stderr
    if argv[0] == "finish":
        started = _run(repo, START)
        assert started.returncode == 0, started.stdout + started.stderr
        argv[2] = json.loads(started.stdout)["record"]
    loss = _seed_documented_loss(repo, argv) if argv[0] == "acknowledge-loss" else None

    done = _run(repo, argv)

    report = json.loads(done.stdout)
    expected = (
        None
        if vault
        else REFUSED_ON_A_FRESH_LEDGER.get(
            argv[0] + next((flag for flag in (" --vault", " --project") if flag[1:] in argv), "")
        )
    )
    if expected is not None:
        assert expected in str(report.get("refused")), report
        return
    assert not isinstance(report.get("refused"), str), report
    assert done.returncode == 0 or argv[0] in REFUSING, done.stdout
    if loss is not None:
        assert report["appended"]
        history = [one for one in _stored_events(repo) if one["record"] == loss.record]
        assert not any(one["seq"] in loss.sequence for one in history)
        losses = [
            one["payload"]["body"]
            for one in history
            if one["kind"] == "artifact" and one["payload"].get("artifact") == "sequence-loss"
        ]
        assert len(losses) == 1
        assert losses[0]["missing_sequences"] == loss.sequence
        assert losses[0]["reason"] == loss.reason
        assert losses[0]["evidence"] == loss.evidence
        checked = _run(repo, ["fsck", loss.directory])
        assert checked.returncode == 0, checked.stdout + checked.stderr
        findings = json.loads(checked.stdout)["findings"]
        assert [(one["kind"], one["severity"]) for one in findings] == [
            ("acknowledged-sequence-loss", "warning")
        ]
    assert {path.name for path in repo.iterdir()} <= LEFT_BEHIND | (
        {".basicly-tracker.toml"} if vault else set()
    )


def test_the_reference_names_every_command_the_parser_defines() -> None:
    parser = cli.arguments.parser(cli._extended)
    commands = next(
        action.choices for action in parser._actions if isinstance(action.choices, dict)
    )
    headings = set(
        re.findall(r"^### (\S+)$", (KIT_DIR / "REFERENCE.md").read_text("utf-8"), re.MULTILINE)
    )

    assert headings == set(commands)
