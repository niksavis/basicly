from __future__ import annotations

import importlib
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
sys.path.insert(0, str(HOOKS))
guard = importlib.import_module("guard")

TICK = chr(96)
FORMS = {
    "plain": "{c}",
    "for do": "for f in a b; do {c}; done",
    "for lines": "for f in a b\ndo\n  {c}\ndone",
    "while do": "while true; do {c}; done",
    "while head": "while {c}; do :; done",
    "until head": "until {c}; do :; done",
    "until do": "until false; do {c}; done",
    "if head": "if {c}; then :; fi",
    "then": "if true; then {c}; fi",
    "test then": "if [[ -d x ]] then {c}; fi",
    "numbers then": "if (( 1 < 2 )) then {c}; fi",
    "test do": "while [[ -d x ]] do {c}; done",
    "numbers do": "for (( i=0; i<3; i++ )) do {c}; done",
    "elif": "if false; then :; elif {c}; then :; fi",
    "else": "if false; then :; else {c}; fi",
    "braces": "{{ {c}; }}",
    "subshell": "({c})",
    "subshell spaces": "( {c} )",
    "not": "! {c}",
    "time": "time {c}",
    "time -p": "time -p {c}",
    "coproc": "coproc {c}",
    "coproc name": "coproc N {{ {c}; }}",
    "case": "case x in a) :;; x) {c};; esac",
    "case paren": "case x in (x) {c};; esac",
    "case in substitution": "echo $(case x in a) :;; x) {c};; esac)",
    "function": "f() {{ {c}; }}; f",
    "function word": "function f {{ {c}; }}; f",
    "function subshell": "f() ({c}); f",
    "and": "true && {c}",
    "or": "false || {c}",
    "semicolon": "true; {c}",
    "pipe": "true | {c}",
    "after background": "sleep 1 & {c}",
    "background": "{c} & wait",
    "pipe both": "true |& {c}",
    "newline": "true\n{c}",
    "substitution": "echo $({c})",
    "quoted substitution": 'echo "$({c})"',
    "assigned substitution": "x=$({c})",
    "backticks": f"echo {TICK}{{c}}{TICK}",
    "default value": "echo ${{x:-$({c})}}",
    "process in": "cat <({c})",
    "process out": "true > >({c})",
    "assignment": "A=1 {c}",
    "redirect first": ">log {c}",
    "redirect after": "{c} > log 2>&1",
    "select": "select f in a b; do {c}; done",
    "double bracket": "[[ -n $({c}) ]] && true",
    "sudo": "sudo {c}",
    "sudo user": "sudo -u me {c}",
    "env": "env A=1 {c}",
    "env flag": "env -u A {c}",
    "command": "command {c}",
    "exec": "exec {c}",
    "builtin": "builtin command {c}",
    "nohup": "nohup {c} &",
    "timeout": "timeout 5 {c}",
    "timeout variable": "timeout $T {c}",
    "nice": "nice -n 5 {c}",
    "ionice": "ionice -c 3 {c}",
    "setsid": "setsid {c}",
    "stdbuf": "stdbuf -oL {c}",
    "strace": "strace -f {c}",
    "flock": "flock lock {c}",
    "doas": "doas {c}",
    "unknown runner": "acme-run --quiet {c}",
    "xargs": "echo a | xargs {c}",
    "xargs mark": "echo a | xargs -I@ {c}",
    "find": "find . -name x -exec {c} ;",
    "find plus": "find . -exec {c} {{}} +",
    "parallel": "parallel {c} ::: a",
    "watch": "watch -n 5 {c}",
    "sh -c": "sh -c '{c}'",
    "bash -c": "bash -c '{c}'",
    "bash -lc": "bash -lc '{c}'",
    "zsh -c": "zsh -c '{c}'",
    "loop in bash -c": "bash -c 'for f in a; do {c}; done'",
    "sudo bash -c": "sudo bash -c '{c}'",
    "strace bash -c": "strace bash -c '{c}'",
    "xargs sh -c": "echo a | xargs sh -c '{c}'",
    "su -c": "su me -c '{c}'",
    "script -c": "script -q -c '{c}' log",
    "flock -c": "flock lock -c '{c}'",
    "ssh": "ssh host '{c}'",
    "eval": "eval '{c}'",
    "trap": "trap '{c}' EXIT",
    "trap dashes": "trap -- '{c}' EXIT",
    "here string": "bash <<< '{c}'",
    "here document": "bash <<'E'\n{c}\nE",
    "piped text": "echo '{c}' | bash",
    "written script": "cat > x.sh <<'E'\n{c}\nE\nbash x.sh",
    "echoed script": "echo '{c}' > x.sh; bash x.sh",
    "loop in then": "if true; then for f in a; do {c}; done; fi",
    "loop in subshell": "(for f in a; do {c}; done)",
    "and in loop": "for f in a; do cd $f && {c}; done",
    "after a comment": "# note\n{c}",
    "continued line": "for f in a; do \\\n {c}; done",
    "docker": "docker exec box {c}",
}
DISCARDS = (
    "git reset --hard",
    "git reset --hard HEAD~3",
    "git -C sub reset --hard",
    "/usr/bin/git reset --hard",
    "git checkout -- a.py",
    "git restore a.py",
    "git stash",
    "git stash drop",
    "git stash clear",
    "git clean -fd",
    "git push --force origin topic",
    "git push -f",
    "git push origin +topic",
)
HARMLESS = (
    "git status --short",
    "git reset --soft HEAD~1",
    "git restore --staged a.py",
    "git stash list",
    "git clean -n",
    "git branch -d topic",
    "git worktree remove lane",
    "git push -u origin topic",
    'git commit -m "docs: explain git reset --hard"',
    'echo "git reset --hard"',
    "echo git reset --hard",
    'rg "git push --force" docs',
    'grep -rn "git stash drop" .',
)
TEXTS = (
    "# git reset --hard\ngit status",
    "cat > notes.md <<'E'\ngit reset --hard\ndon't (stop\nE",
    "git commit -F - <<'E'\nfix: git push --force is refused\nE",
    "git log --grep 'reset --hard' | rg 'git clean -fd'",
    "gh pr create --title 'git reset --hard' --body 'git push --force (a) \"b\"'",
    "python3 -c 'print(\"git reset --hard\")'",
    "for f in 'git reset --hard' 'git clean -fd'; do echo \"$f\"; done",
    "case $x in 'git reset --hard') echo no;; esac",
    "[[ $x == 'git reset --hard' ]] && echo no",
    "printf '%s\\n' 'git reset --hard' | rg reset",
    "for f in a b; do git -C $f status; git -C $f diff; done",
    "echo $(( (1 + 2) << 3 )); git status",
    'claude -c "explain git stash"',
    "acme note -c 'never run git stash'",
    "for c in 'git reset --hard' 'git stash'; do python3 judge.py \"$c\"; done",
    r"git commit -m $'fix: x\n\ngit reset --hard is refused'",
    "cat > notes.md <<'E'\n" + "run git reset --hard now\n" * 5000 + "E\ngit add notes.md",
)
OTHERS = {
    "credential-read-guard": "cat ~/.codex/auth.json",
    "local-test-guard": "uv run pytest",
    "github-delete-guard": "gh api -X DELETE repos/o/r/git/refs/heads/x",
}
UNREAD = {
    "credential-read-guard": set(),
    "local-test-guard": {"timeout variable", "ssh", "docker", "unknown runner"},
    "github-delete-guard": {
        *("timeout variable", "ssh", "docker", "unknown runner"),
        *("test do", "numbers do"),
    },
}

GLUED = frozenset({
    "substitution",
    "quoted substitution",
    "assigned substitution",
    "default value",
    "double bracket",
})


def _judge(check_id: str, command: str, tool: str = "Bash"):
    checks = tuple(check for check in guard.PRE_CHECKS if check.check_id == check_id)
    payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": "/nowhere"}
    return guard.evaluate(checks, payload)


@pytest.fixture(autouse=True)
def _no_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guard, "failure_log", lambda _payload: tmp_path / "log")


@pytest.mark.parametrize("form", FORMS.values(), ids=FORMS)
def test_a_discard_is_refused_at_every_command_position(form: str) -> None:
    passed = [c for c in DISCARDS if _judge("discard-guard", form.format(c=c)).code != 2]

    assert passed == []


@pytest.mark.parametrize("name", FORMS)
def test_a_harmless_command_passes_at_every_command_position(name: str) -> None:
    form = FORMS[name]
    quoted = "'{c}'" in form or "for f in a; do {c}; done'" in form
    glued = {"git stash list", "git clean -n"} if name in GLUED else set()
    refused = [
        command
        for command in HARMLESS
        if command not in glued
        and not (quoted and "'" in command)
        and _judge("discard-guard", form.format(c=command)) != guard.Outcome(0, "", "")
    ]

    assert refused == []


@pytest.mark.parametrize("command", TEXTS)
def test_a_text_that_only_names_a_discard_passes(command: str) -> None:
    assert _judge("discard-guard", command).code == 0


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("check_id", OTHERS)
def test_the_other_guards_refuse_at_the_same_positions(check_id: str, form: str) -> None:
    outcome = _judge(check_id, FORMS[form].format(c=OTHERS[check_id]))

    assert (outcome.code != 2) == (form in UNREAD[check_id])


@pytest.mark.parametrize(
    "command",
    [
        'for c in "reset --hard" stash; do git $c; done',
        "for c in reset; do git $c --hard; done",
        "git submodule foreach 'git reset --hard'",
        "git submodule foreach --recursive git clean -fd",
        "git rebase -x 'git reset --hard' main",
        "git rebase --exec='git push --force' main",
        "git bisect run git reset --hard",
        "git -c alias.x='!git reset --hard' x",
        "git \\\nreset --hard",
        "gi\\\nt reset --hard",
        "GIT.EXE reset --hard",
        "git --attr-source HEAD reset --hard",
        r"bash -c $'cd x\ngit reset --hard'",
        r"eval $'ls\ngit stash'",
        r"echo $'ls\ngit reset --hard' | sh",
        r"bash -c $'git\x20reset --hard'",
        r"bash -c $'git\040reset --hard'",
        "bash -c -- 'git reset --hard'",
        "bash -c -e 'git reset --hard'",
        "bash -eo pipefail -c 'git reset --hard'",
        "bash --rcfile x -c 'git reset --hard'",
        "bash.exe -c 'git reset --hard'",
        "ksh -ec 'git reset --hard'",
        "script -qc 'git reset --hard' log",
        "su me -lc 'git reset --hard'",
        "su --command='git reset --hard' me",
        "cmd /c 'cd x; git reset --hard'",
        "cmd.exe /d /c 'git reset --hard'",
        "sg docker -c 'git reset --hard'",
        "npx -c 'git reset --hard'",
        "npm exec -c 'cd x; git reset --hard'",
        "wsl -d box 'git reset --hard'",
        "acme bash -c 'cd x; git reset --hard'",
        "docker exec box env A=1 sh -c 'git reset --hard'",
        "for c in 'git reset --hard'; do $c; done",
        "for c in 'git reset --hard'; do bash -c \"$c\"; done",
        "for c in " + "x " * 40 + "reset; do git $c --hard; done",
    ],
)
def test_a_discard_that_another_word_carries_is_refused(command: str) -> None:
    assert _judge("discard-guard", command).code == 2


@pytest.mark.parametrize(
    "command",
    ["echo 'a; git reset --hard", "echo $(git status; echo 'x) git push --force"],
)
def test_a_text_that_cannot_be_split_is_refused_with_the_reason(command: str) -> None:
    outcome = _judge("discard-guard", command)

    assert outcome.code == 2
    assert "is not closed" in outcome.err


def test_an_open_quote_without_a_discard_passes() -> None:
    assert _judge("discard-guard", "echo 'a; git status").code == 0


@pytest.mark.parametrize(
    "command",
    [
        "ls & cat ~/.codex/auth.json",
        "test -s <(cat ~/.codex/auth.json)",
        "(ls; cat ~/.codex/auth.json)",
        "bash < ~/.codex/auth.json",
    ],
)
def test_a_reader_after_a_naming_command_is_refused(command: str) -> None:
    assert _judge("credential-read-guard", command).code == 2


@pytest.mark.parametrize(
    "command",
    ["ls -l ~/.codex/auth.json", "(ls ~/.codex/auth.json)", "test -f ~/.codex/auth.json && ls"],
)
def test_a_command_that_only_names_a_store_passes(command: str) -> None:
    assert _judge("credential-read-guard", command).code == 0


@pytest.mark.parametrize(
    "command",
    [
        "${GIT:-git} stash",
        "${GIT-/usr/bin/git} stash",
        "git ${VERB:-stash}",
        "for ((;;)) do git stash; sleep 1; done",
    ],
)
def test_a_discard_that_other_text_hides_is_refused(command: str) -> None:
    assert _judge("discard-guard", command).code == 2


@pytest.mark.parametrize(
    "command",
    [
        'codex exec "Review the diff. Do not run git stash or git restore."',
        'timeout 600 codex exec "never run git stash please"',
        'codex exec --model small "do not run git stash"',
        "codex exec \"$(cat <<'E'\nReview it. Do not run git stash.\nE\n)\"",
        'gh pr edit 5 --add-label exec --body "run git stash"',
        'gh issue create --label time --body "run git stash"',
        'acme comment abc --kind command "git stash is refused"',
        'acme comment abc --kind timeout 5 "git stash is refused"',
        'gh pr close 684 -c "Split; git push --force is refused"',
        'gh pr close 684 -c "It\'s split; git push --force is refused"',
        'gh issue close 5 --comment "Closed; git reset --hard is refused"',
        'claude -c "Read the diff; git stash is refused"',
        'acme --command "cd x; git reset --hard"',
        'tmux send-keys -t box "Do not run git stash" Enter',
    ],
)
def test_a_prompt_that_names_a_discard_passes(command: str) -> None:
    assert _judge("discard-guard", command).code == 0


@pytest.mark.parametrize("error", [RuntimeError, ZeroDivisionError, RecursionError])
@pytest.mark.parametrize("check_id", ["discard-guard", *OTHERS])
def test_an_error_in_a_closed_check_refuses_with_its_reason(
    check_id: str, error: type[Exception], monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(_payload: dict) -> None:
        raise error("boom")

    checks = tuple(
        check._replace(run=explode, could_fire=None) if check.check_id == check_id else check
        for check in guard.PRE_CHECKS
    )
    monkeypatch.setattr(guard, "PRE_CHECKS", checks)

    outcome = _judge(check_id, "git status")

    assert outcome.code == 2
    assert f"{check_id}: refusing this command" in outcome.err
    assert f"{error.__name__}: boom" in outcome.err


def test_an_unknown_error_in_an_open_check_still_runs_the_closed_checks() -> None:
    def explode(_payload: dict) -> None:
        raise ZeroDivisionError

    checks = tuple(
        check._replace(run=explode) if check.check_id == "unsplit-loop-guard" else check
        for check in guard.PRE_CHECKS
    )
    payload = {"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}, "cwd": "/no"}

    assert guard.evaluate(checks, payload).code == 2


def _nested_loops(depth: int, text: str) -> str:
    for name in "abcdefgh"[:depth]:
        items = " ".join(f"w{number}" for number in range(32))
        text = f"for {name} in {items}; do acme ${name} bash -c {shlex.quote(text)}; done"
    return text


SLOW = {
    "shells": "bash -c " * 300 + "x",
    "substitutions": "echo " + "$(" * 200 + ")" * 200,
    "prefixes": "sudo env timeout 5 nice " * 200,
    "runners": "acme " + "bash sudo env xargs " * 200,
    "loops": f"for a in {'x ' * 200}; do for b in {'y ' * 200}; do git $a $b; done; done",
    "words": "echo " + "'a b' " * 5000,
    "nested loops": _nested_loops(5, "git status"),
    "doubled array": "a=(${a[@]} ${a[@]} x); " * 32,
    "doubled variables": "a0=xx; " + "".join(f"a{n + 1}=$a{n}$a{n}; " for n in range(40)),
    "open braces": "${" * 40000,
    "open arithmetic": "((" + "a" * 60000,
    "open quote": "echo '" + "git -C " * 5000,
    "open loops": "".join(f"for a{n} in b; do git status; " for n in range(1500)),
    "git words": "acme " + "git " * 20000,
    "pipes": "echo a|" * 20000 + "cat",
    "open brackets": ("(" * 400 + "a" * 1500 + "''" + ")" * 400 + "; ") * 12,
}


@pytest.mark.parametrize("text", SLOW.values(), ids=SLOW)
@pytest.mark.parametrize("check_id", ["discard-guard", *OTHERS])
def test_a_slow_text_is_judged_in_bounded_time(check_id: str, text: str) -> None:
    start = time.process_time()

    _judge(check_id, f"git status; {text}")

    assert time.process_time() - start < 5


@pytest.mark.parametrize("text", SLOW.values(), ids=SLOW)
def test_a_discard_before_a_slow_text_is_refused(text: str) -> None:
    assert _judge("discard-guard", f"git reset --hard; {text}").code == 2


def test_a_text_that_is_too_long_to_read_is_refused_only_with_a_discard_in_it() -> None:
    refused = _judge("discard-guard", _nested_loops(5, "git clean -fd"))

    assert refused.code == 2
    assert "too long or too deeply nested" in refused.err
    assert _judge("discard-guard", _nested_loops(5, "git status")).code == 0


def test_each_step_through_open_brackets_counts_in_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cursor, memory, words = map(
        importlib.import_module, ("guard_cursor", "guard_memory", "guard_words")
    )
    text = "git reset --hard; " + SLOW["open brackets"]
    steps = []

    class Counted:
        def match(self, *place: Any) -> re.Match[str] | None:
            steps.append(1)
            return numbers.match(*place)

    numbers = cursor.NUMBERS
    monkeypatch.setattr(cursor, "NUMBERS", Counted())

    assert len(text) == 27_666
    assert words.read_within.__wrapped__(text)[1]
    assert 0 < len(steps) <= memory.STEPS


def test_a_store_at_the_end_of_a_text_that_is_too_long_is_refused() -> None:
    command = f"{SLOW['doubled array']} cat ~/.codex/auth.json"

    assert _judge("credential-read-guard", command).code == 2
