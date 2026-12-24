from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from tests.kit_board_client import Client as BoardClient
from tests.kit_deployment_helpers import REPO_ROOT, _load
from tests.test_kit_vault_cli_wiring import _environment, bare
from tests.test_kit_vault_view import _carry, _ev, _push
from tests.test_tracker_mcp import Client as McpClient
from tests.test_tracker_mcp import command

__all__ = ["_environment", "bare"]

CLI = REPO_ROOT / ".basicly/core/kit/tracker/cli.py"
WORDS = 'launcher "was replaced"'


def _clean() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _created(record: str, title: str) -> dict[str, object]:
    return _ev(record, "created", {"title": title, "issue_type": "task"})


@pytest.fixture
def root(tmp_path: Path, bare: Path) -> Path:
    joined = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(joined)], check=True, env=_clean())
    joining = _run(joined, str(CLI), "vault-init", f"--vault={bare}", "--prefix=acme", "--yes")
    assert joining.returncode == 0, joining.stderr or joining.stdout
    made = [_created(f"{name}-a{n}", f"work {n}") for name in ("acme", "other") for n in range(8)]
    made += [
        _ev(f"{name}-a{n}", "comment", {"text": f"launcher {n} was replaced"}, n + 1)
        for name in ("acme", "other")
        for n in range(1, 8)
    ]
    made += [_created("acme-t1", "The launcher was replaced")]
    made += [_ev("acme-t1", "status", {"status": "open"}, 2)]
    _push(tmp_path, bare, "m1", _carry(made))
    synced = _run(joined, str(CLI), "sync", f"--vault={bare}")
    assert synced.returncode == 0, synced.stderr or synced.stdout
    subprocess.run(["git", "-C", str(joined), "add", "-A"], check=True, env=_clean())
    return joined


def _run(root: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *argv],
        cwd=root,
        env=_clean(),
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def _kit(root: Path, *argv: str) -> Any:
    done = _run(root, str(CLI), "search", ".basicly/ledger", *argv)
    assert done.returncode == 0, done.stderr or done.stdout
    return json.loads(done.stdout)


def _status(root: Path) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--ignored"],
        env=_clean(),
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _agent(root: Path, name: str, **asked: str) -> Any:
    client = McpClient(command(root), root)
    try:
        client.start(name)
        return client.tool("search", **asked)
    finally:
        client.close()


def test_the_mcp_server_gives_the_hits_of_the_cli_and_no_new_file(root: Path) -> None:
    before = _status(root)
    everything, own = _kit(root, WORDS), _kit(root, "--own-project", WORDS)

    wide = _agent(root, "claude-code", query=WORDS)["structuredContent"]["report"]
    walled = _agent(root, "codex-mcp-client", query=WORDS)["structuredContent"]["report"]
    refused = _agent(root, "codex-mcp-client", query=WORDS, project="other")

    assert everything["found"] == 15
    assert everything["hits"][0]["id"] == "acme-t1"
    assert (wide["found"], wide["hits"]) == (15, everything["hits"])
    assert own["found"] == 8
    assert (walled["found"], walled["hits"]) == (8, own["hits"])
    assert refused["isError"]
    assert "searches only the project acme" in refused["content"][0]["text"]
    assert _status(root) == before


def test_the_board_gives_the_hits_of_the_cli_for_its_own_project(root: Path) -> None:
    board = _load(REPO_ROOT / ".basicly/core/kit/board/server.py", "search_board_server")
    served = board.make_server(root / ".basicly/ledger", "127.0.0.1", 0)
    thread = threading.Thread(target=served.serve_forever, daemon=True)
    thread.start()
    try:
        client = BoardClient(served.server_address[1])
        path = "/api/v1/search?query=launcher%20%22was%20replaced%22"
        status, found = client.call("GET", path)
        nothing = client.call("GET", "/api/v1/search?query=--project")
        empty = client.call("GET", "/api/v1/search")
    finally:
        served.shutdown()
        served.server_close()

    own = _kit(root, "--own-project", WORDS)
    assert (status, found["found"], found["hits"]) == (200, 8, own["hits"])
    assert (nothing[0], nothing[1]["found"]) == (200, 0)
    assert empty[0] >= 400


@pytest.mark.parametrize("mark", ["CODEX_THREAD_ID", "COPILOT_AGENT_SESSION_ID"])
def test_nothing_found_names_the_only_project_that_the_session_searched(
    root: Path, monkeypatch: pytest.MonkeyPatch, mark: str
) -> None:
    monkeypatch.delenv("CODEX_THREAD_ID", raising=False)
    monkeypatch.delenv("COPILOT_AGENT_SESSION_ID", raising=False)
    assert "every project of the vault: acme, other" in _kit(root, "absent")["nothing"]

    monkeypatch.setenv(mark, "t1")

    assert "project acme, no other project" in _kit(root, "absent")["nothing"]


@pytest.mark.parametrize(
    ("client", "searched"),
    [
        ("claude-code", "every project of the vault: acme, other"),
        ("codex-mcp-client", "project acme, no other project"),
        ("some-editor", "project acme, no other project"),
    ],
)
def test_nothing_found_through_mcp_names_what_was_searched(
    root: Path, client: str, searched: str
) -> None:
    found = _agent(root, client, query="absent")["structuredContent"]["report"]

    assert searched in found["nothing"]


def test_a_codex_session_cannot_search_another_project(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEX_THREAD_ID", "t1")

    assert {hit["id"].partition("-")[0] for hit in _kit(root, WORDS)["hits"]} == {"acme"}
    done = _run(root, str(CLI), "search", ".basicly/ledger", "--project", "other", WORDS)

    assert done.returncode == 1
    assert "searches its own project only" in json.loads(done.stdout)["refused"]
