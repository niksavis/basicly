from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".basicly" / "core" / "hooks" / "internal-info-scan.py"


def _load_module() -> Any:
    spec = importlib.util.spec_from_file_location("internal_info_scan_hook", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scan = _load_module()
privacy = scan.privacy()
EMPLOYER, ACCOUNT = privacy.SHIPPED_PHRASES[1].split()
CLEAN_ENV = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
LOCAL = '[[privacy.denied]]\nname = "corp-domain"\ntoken = "Internal.Example"\n'


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True, env=CLEAN_ENV
    ).stdout


def _run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env=CLEAN_ENV,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "consumer"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "tester@example.invalid")
    _git(root, "config", "user.name", "Tester")
    (root / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(root, "add", "seed.txt")
    _git(root, "commit", "-q", "-m", "seed")
    return root


def _stage(root: Path, text: str) -> None:
    (root / "note.txt").write_text(text + "\n", encoding="utf-8")
    _git(root, "add", "note.txt")


def test_the_hook_carries_no_phrase_of_its_own() -> None:
    text = privacy.normalized(SCRIPT.read_text(encoding="utf-8"))
    assert not [phrase for phrase in privacy.SHIPPED_PHRASES if phrase in text]


@pytest.mark.parametrize(
    "line",
    [
        f"the agent runs on my {EMPLOYER} {ACCOUNT}",
        f"the agent runs on my {EMPLOYER.title()}'s {ACCOUNT}",
        f"the agent runs on my {EMPLOYER}\N{RIGHT SINGLE QUOTATION MARK}s {ACCOUNT}s",
        f"the agent runs on an {EMPLOYER.upper()}-{ACCOUNT.upper()}",
    ],
)
def test_a_shipped_phrase_is_found_in_any_spelling(line: str) -> None:
    assert privacy.hit(line, privacy.rules()) == privacy.SHIPPED_RULE


@pytest.mark.parametrize("line", [f"a net{'work'} {ACCOUNT} on the router", "a work session"])
def test_a_phrase_inside_another_word_is_not_found(line: str) -> None:
    assert privacy.hit(line, privacy.rules()) is None


def test_a_local_rule_adds_to_the_shipped_phrases() -> None:
    held = privacy.rules(
        privacy.local_rules({
            "privacy": {"denied": [{"name": "corp-domain", "token": "Internal.Example"}]}
        })
    )
    assert privacy.hit("contact dev@INTERNAL.example", held) == "corp-domain"
    assert privacy.hit(f"my {EMPLOYER} {ACCOUNT}", held) == privacy.SHIPPED_RULE


def test_malformed_local_entries_are_skipped() -> None:
    data = {
        "privacy": {
            "denied": [
                {"name": "no-token"},
                {"token": "no-name"},
                "corp",
                {"name": "good", "token": "tok"},
            ]
        }
    }
    assert [name for name, _ in privacy.local_rules(data)] == ["good"]
    assert privacy.local_rules({"privacy": {"denied": "corp-domain"}}) == []


def test_the_pragma_silences_a_reviewed_false_positive() -> None:
    line = f"see https://example.org/{EMPLOYER}-{ACCOUNT}/  # {privacy.ALLOW_PRAGMA}"
    assert privacy.hit(line, privacy.rules()) is None


def test_a_fresh_consumer_refuses_a_shipped_phrase_from_main(repo: Path) -> None:
    _stage(repo, f"runs on the {EMPLOYER} {ACCOUNT}")
    refused = _run(repo)
    assert refused.returncode == 1
    assert "note.txt:1: " + privacy.SHIPPED_RULE in refused.stderr


def test_a_lane_refuses_a_shipped_phrase_and_a_main_checkout_rule(repo: Path) -> None:
    (repo / "basicly.local.toml").write_text(LOCAL, encoding="utf-8")
    lane = repo.parent / "lane"
    _git(repo, "worktree", "add", "-q", "-b", "lane", str(lane))
    _stage(lane, f"runs on the {EMPLOYER} {ACCOUNT}")
    assert _run(lane).returncode == 1
    _stage(lane, "mail dev@internal.example")
    refused = _run(lane)
    assert refused.returncode == 1
    assert "corp-domain" in refused.stderr


def test_an_unlisted_line_passes(repo: Path) -> None:
    _stage(repo, "the agent runs in a sandbox")
    assert _run(repo).returncode == 0


def test_a_commit_message_with_a_shipped_phrase_is_refused(repo: Path) -> None:
    message = repo / "COMMIT_EDITMSG"
    message.write_text(
        f"docs: note the {EMPLOYER} {ACCOUNT}\n# {EMPLOYER} {ACCOUNT}\n", encoding="utf-8"
    )
    refused = _run(repo, str(message))
    assert refused.returncode == 1
    assert "commit message:1: " in refused.stderr
    message.write_text(f"docs: note the sandbox\n# {EMPLOYER} {ACCOUNT}\n", encoding="utf-8")
    assert _run(repo, str(message)).returncode == 0
