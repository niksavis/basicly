from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"))
traps = importlib.import_module("guard_traps")


@pytest.mark.parametrize(
    "command",
    [
        "git ls-files | grep -v '^.basicly/' | head -50 && git remote -v",
        "git ls-files | head -50 && git remote -v && grep -rn 'def clamp' . | grep -v .basicly",
        "git log --oneline | head -5 && git status --short",
        "cat limits.py | head -40 && ls",
        "rg -n clamp src 2>/dev/null | head && ls tests",
        "ls | sort -r | uniq -c | head && ls; git status",
    ],
)
def test_a_plain_list_may_be_cut_before_another_list(command: str) -> None:
    assert traps.ps_unread_pipe_filters(command) == ()


@pytest.mark.parametrize(
    "after",
    [
        "echo ok",
        "git commit -m x",
        "git push",
        "make",
        "unknown-tool",
        "git remote add x y",
        "git remote -v x",
        "ls && git push",
        "ls | xargs rm",
        "ls || echo missing",
        "ls > out.txt",
        "ls &",
        "ls $(make)",
        "",
    ],
)
def test_a_list_before_another_kind_of_command_stays_refused(after: str) -> None:
    assert traps.ps_unread_pipe_filters(f"git ls-files | head && {after}")


@pytest.mark.parametrize(
    "pipeline",
    [
        "pytest | head",
        "make | tail",
        "uv run ruff check . | tail -3",
        "git push origin main | tail -5",
        "git diff --check | head",
        "git fetch | tail -1",
        "git -c core.pager=x log | head",
        "npm test | grep -v ok | head",
        "unknown-tool | head",
        "ls | xargs pytest | head",
        "cat $(pytest) | head",
        "cat `pytest` | head",
        "cat <(pytest) | head",
        "env pytest | head",
        "FLAG=1 pytest | head",
        "rg TODO | tee out.txt",
        "cat a > b | head",
        "rg --pre ./run x | head",
        "rg --pre=./run x | head",
        "rg --pre-glob '*.pdf' x | head",
        "rg --hostname-bin ./run x | head",
        "git log --output=x | head",
        "git show --output x | head",
        "git show --outp x | head",
        "git log -p --ext-diff | head",
        "git show --textconv | head",
        "ls | sort -o out.txt | head",
        "ls | sort -ro out.txt | head",
        "ls | sort --output=out.txt | head",
        "ls | sort --compress-program=./run | head",
        "ls | uniq - out.txt | head",
        "ls | rg --pre ./run x | head",
        "cat 'unclosed | head",
    ],
)
def test_a_pipeline_that_does_more_than_list_stays_refused(pipeline: str) -> None:
    assert not traps.ps_chain_lists(traps.ps_split_with_operators(f"{pipeline} && ls"), 1)


@pytest.mark.parametrize("command", ["make | tail && git push", "pytest | head && ls"])
def test_the_guard_refuses_a_lost_gate_status(command: str) -> None:
    assert traps.ps_unread_pipe_filters(command)


@pytest.mark.parametrize(
    "command", ["ls /x | head || ls", "ls | head; echo $?", "if git ls-files | head; then ls; fi"]
)
def test_a_list_whose_status_is_read_stays_refused(command: str) -> None:
    assert traps.ps_unread_pipe_filters(command)


def test_a_list_in_the_background_stays_refused() -> None:
    assert traps.ps_unread_pipe_filters("ls | head && ls", background=True)


def test_the_refusal_names_the_ways_out() -> None:
    payload = {"tool_name": "Bash", "tool_input": {"command": "git ls-files | head && make"}}

    refused = traps.pipe_status_guard(payload)

    assert refused is not None
    assert "split the commands or use set -o pipefail" in refused.err
