from __future__ import annotations

import importlib.util
import os
import random
import re
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"
RESET, STASH, FORCE = "git reset --hard", "git stash", "git push --force"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_nested_test", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / ".basicly").mkdir()
    return tmp_path


def _ask(command: str, folder: Path) -> tuple[int, str]:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(folder)}
    found = guard.evaluate(guard.PRE_CHECKS, payload)
    return found.code, found.err


def _approved(command: str, age: int = 1) -> str:
    stamp = datetime.now(UTC) - timedelta(minutes=age)
    return f"BASICLY_APPROVAL=basicly-abc@{stamp:%Y-%m-%dT%H:%MZ} {command}"


@pytest.mark.parametrize("command", [RESET, STASH, FORCE])
@pytest.mark.parametrize(
    "form",
    [
        "for f in a b; do X; done",
        "while read f; do X; done",
        "until a; do X; done",
        "while X; do a; done",
        "if X; then a; fi",
        "if a; then X; fi",
        "if a; then b; else X; fi",
        "if a; then b; elif X; then c; fi",
        "case a in a) X;; esac",
        "{ X; }",
        "(X)",
        "! X",
        "time X",
        "f() { X; }; f",
        "bash -c '(X)'",
        "eval 'if a; then X; fi'",
        "bash <<E\nX\nE",
        "cat > a.sh <<'E'\nX\nE\nbash a.sh",
        "for f in a; do\n  X\ndone",
    ],
)
def test_a_nested_command_gets_the_refusal_of_the_plain_command(
    folder: Path, form: str, command: str
) -> None:
    code, text = _ask(form.replace("X", command), folder)
    plain = _ask(command, folder)[1]

    assert code == 2
    assert text.startswith(f"discard-guard: refusing {command!r}: ")
    assert plain.strip() in text


@pytest.mark.parametrize(
    "command",
    [
        "for f in a b; do git status; done",
        "while read f; do git log -1 $f; done",
        "for f in a b; do git push; done",
        "if true; then git stash list; fi",
        "(git restore --staged a)",
        "{ git clean -nd; }",
        "git commit -F - <<'E'\nfix: (git reset --hard) in a loop\nE",
        "echo 'do git reset --hard; done'",
        "for f in a; do echo git stash; done",
        "git log --grep '(git stash)'",
    ],
)
def test_a_command_that_discards_nothing_passes(folder: Path, command: str) -> None:
    assert _ask(command, folder) == (0, "")


@pytest.mark.parametrize(
    "form",
    [
        "X",
        "cd a && X",
        "X; for f in a; do git status; done",
        "X 2>/dev/null",
        'bash -c "X"',
        "X # a note",
        "echo 'a # b'; X",
        "ls # it's a note\nX",
    ],
)
def test_a_fresh_approval_passes_a_command_that_stands_on_its_own(folder: Path, form: str) -> None:
    assert _ask(form.replace("X", _approved(STASH)), folder) == (0, "")


@pytest.mark.parametrize("place", [" git", " stash"])
def test_a_fresh_approval_passes_a_command_on_two_lines(folder: Path, place: str) -> None:
    command = _approved(STASH).replace(place, " \\\n" + place)

    assert _ask(command, folder) == (0, "")


@pytest.mark.parametrize(
    "command",
    [
        f"for f in a b; do {_approved(RESET)}; done",
        f"{_approved(RESET)}; ({RESET})",
        f"{_approved(STASH)}; for f in a; do {RESET}; done",
        f"{_approved(STASH)} # x; {_approved(STASH)}\n({RESET})",
        f"{_approved(STASH)} # x; {_approved(STASH)}\n({STASH})",
        f"{_approved(STASH)}; {_approved(STASH)}; ({RESET})",
    ],
)
def test_an_approval_does_not_cover_a_nested_command(folder: Path, command: str) -> None:
    code, text = _ask(command, folder)

    assert code == 2
    assert "not after a word such as do or then and not after a bracket" in text


@pytest.mark.parametrize("line", ["\\\n", "\\\n  ", "\\\n\\\n"], ids=["join", "indented", "twice"])
@pytest.mark.parametrize("command", [RESET, STASH, "git clean -fd", "git checkout -- a"])
def test_a_command_on_two_lines_is_read_as_one(folder: Path, command: str, line: str) -> None:
    split = command.replace(" ", " " + line)

    assert _ask(split, folder)[0] == 2
    assert _ask(_approved(split, age=90), folder)[0] == 2
    assert _ask(f"BASICLY_APPROVAL=basicly-abc@2026-13-45T99:99Z {split}", folder)[0] == 2
    assert _ask(_approved(split), folder) == (0, "")


@pytest.mark.parametrize(
    ("command", "code"),
    [
        ('git "re\\\nset" --hard', 2),
        ("git reset --ha\\\nrd", 2),
        ("gi\\\nt reset --hard", 2),
        ("git reset --hard \\\n# a note", 2),
        ("ls # it's a note\ngit reset --hard", 2),
        ("# don't\ncat <<1\ngit stash\n1\n(git stash)", 2),
        ("git 're\\\nset' --hard", 0),
        ("git reset \\\n# a note\n--hard", 0),
        ("git commit -m 'run git \\\nstash later'", 0),
    ],
)
def test_a_line_end_after_a_backslash_joins_as_in_the_shell(
    folder: Path, command: str, code: int
) -> None:
    assert _ask(command, folder)[0] == code


@pytest.mark.parametrize(
    "form",
    [
        "cat > note.md <<'END-OF-TEXT'\nV\nEND-OF-TEXT\n(X)",
        "cat <<1\nV\n1\n(X)",
        "a=(\nV\n); (X)",
        "command -v 'V'; (X)",
        "echo $'\\'' ; (X) ; echo $'\\'; V #'",
        "cat <<'E-F'\nV\nE-F\n(V)",
        "cat <<'E-F'\nV\nE-F\n( \\\nV)",
        "cat <<'E-F'\nV\nE-F\n{ V; }",
        "x=$(V)",
        "sudo V",
    ],
)
@pytest.mark.parametrize("command", [RESET, STASH])
def test_an_approval_that_does_not_stand_before_the_command_does_not_count(
    folder: Path, form: str, command: str
) -> None:
    code, text = _ask(form.replace("V", _approved(command)).replace("X", command), folder)

    assert code == 2
    assert f"refusing {command!r}: " in text


@pytest.mark.parametrize(
    "form",
    [
        "A=$(pwd) V",
        "sleep 1 & V",
        "cat > a <<'E'\nx\nE\nV",
        "eval 'V'",
        "bash <<'E'\nV\nE",
        "if a; then\nV\nfi",
        "x=1\n\n\tV",
        "\r\nV\r\nls",
    ],
)
def test_an_approval_directly_before_its_command_counts(folder: Path, form: str) -> None:
    assert _ask(form.replace("V", _approved(RESET)), folder) == (0, "")


@pytest.mark.parametrize("form", ["X", "for f in a; do X; done", "(X)"])
def test_the_added_reading_names_an_impossible_date(folder: Path, form: str) -> None:
    command = f"BASICLY_APPROVAL=basicly-abc@2026-13-45T99:99Z git \\\n {RESET[4:]}"

    code, text = _ask(form.replace("X", command), folder)

    assert code == 2
    assert "the approval date 2026-13-45T99:99Z does not exist" in text


def test_the_refusal_shows_the_command_without_an_approval(folder: Path) -> None:
    text = _ask(f"({RESET})\n{_approved(STASH)}", folder)[1]

    assert text.startswith(f"discard-guard: refusing {RESET!r}: ")


def test_a_file_with_many_double_brackets_passes(folder: Path) -> None:
    lines = "const f = g((a) => a.push(b));\n" * 3000

    assert _ask(f"cat > a.js <<EOF\n{lines}EOF\ngit status", folder) == (0, "")


def test_long_words_and_many_options_are_read_in_time() -> None:
    words, wrappers = sys.modules["guard_words"], sys.modules["guard_wrappers"]
    before = time.monotonic()

    assert words.simple_commands("a" * 1_000_000) == [["a" * 1_000_000]]
    assert words.simple_commands("! " * 300_000 + "ls") == [["ls"]]
    assert wrappers.unwrapped(["sudo", *["-E"] * 300_000, "ls"]) == [["ls"]]
    assert wrappers.unwrapped(["uv", "run", *["-q"] * 300_000, "ls"]) == [["ls"]]
    assert time.monotonic() - before < 15


def test_an_approval_counts_on_a_line_of_its_own_in_a_loop(folder: Path) -> None:
    assert _ask(f"for f in a b; do\n{_approved(RESET)}\ndone", folder) == (0, "")


def test_a_check_that_could_not_finish_stops_the_added_reading(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[object] = []
    monkeypatch.setattr(guard, "nested", lambda *given: asked.append(given) or 0)
    grow = "v0=aaaaaaaa; " + "".join(f'v{n + 1}="$v{n}$v{n}"; ' for n in range(60))

    code, text = _ask(grow + "uv run python a.py; (git stash)", folder)

    assert (code, asked) == (2, [])
    assert "a check could not finish" in text


def test_many_options_of_git_are_read_in_time(folder: Path) -> None:
    command = 'a="' + "-p " * 1000 + '"; (git ' + "$a " * 300 + "stash)"
    before = time.monotonic()

    assert _ask(command, folder)[0] == 2
    assert time.monotonic() - before < 20


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-13-01T10:00Z",
        "2026-00-01T10:00Z",
        "2026-02-30T10:00Z",
        "2026-12-24T25:00Z",
        "2026-12-24T10:60Z",
        "2026-12-24T10:00:61Z",
        "2026-13-45T99:99Z",
    ],
)
def test_an_approval_with_an_impossible_date_is_refused(folder: Path, stamp: str) -> None:
    code, text = _ask(f"BASICLY_APPROVAL=basicly-abc@{stamp} {RESET}", folder)

    assert code == 2
    assert text.startswith("discard-guard: refusing ")
    assert f"the approval date {stamp} does not exist" in text


@pytest.mark.parametrize("age", [1, 90])
def test_a_valid_approval_after_an_impossible_date_does_not_count(folder: Path, age: int) -> None:
    wrong = "BASICLY_APPROVAL=basicly-abc@2026-13-01T10:00Z"

    code, text = _ask(f"{wrong} {_approved(RESET, age=age)}", folder)

    assert code == 2
    assert "the approval date 2026-13-01T10:00Z does not exist" in text


def test_a_command_that_the_reader_cannot_finish_is_refused(folder: Path) -> None:
    code, text = _ask("(" * 5000 + RESET, folder)

    assert code == 2
    assert "Split it into several commands" in text
    assert _ask("(" * 5000 + "git status", folder)[0] == 0


@pytest.mark.parametrize(("limit", "value"), [("SECONDS", -1), ("LETTERS", 3)])
def test_a_command_that_costs_too_much_to_read_is_refused(
    folder: Path, monkeypatch: pytest.MonkeyPatch, limit: str, value: int
) -> None:
    monkeypatch.setattr(sys.modules["guard_nested"], limit, value)

    for command in ("echo a; git push", "bash -c 'git push'"):
        code, text = _ask(command, folder)
        assert code == 2
        assert "Split it into several commands" in text
    assert _ask("ls; git status", folder) == (0, "")


@pytest.mark.parametrize(
    "command",
    [
        "v0=aaaaaaaa; " + "".join(f'v{n + 1}="$v{n}$v{n}"; ' for n in range(60)),
        "a=(x); " + "a=(${a[@]} ${a[@]}); " * 60,
        "a=(''); " + 'a=("${a[@]}" "${a[@]}"); ' * 60,
        "((" * 3000,
        "((" * 20_000,
    ],
    ids=["words", "items", "empty-items", "brackets", "many-brackets"],
)
def test_a_text_that_grows_without_end_is_refused_in_time(folder: Path, command: str) -> None:
    before = time.monotonic()

    assert "Split it into several commands" in _ask(command + "git push", folder)[1]
    assert _ask(command + RESET, folder)[0] == 2
    assert time.monotonic() - before < 60


@pytest.mark.parametrize("letters", ["a", "a1", "é"])
def test_one_long_word_in_brackets_is_read_in_time(folder: Path, letters: str) -> None:
    long = "((" + letters * (100_000 // len(letters)) + "; "
    before = time.monotonic()

    assert _ask(long + "(git stash)", folder)[0] == 2
    assert _ask(long + "git status", folder)[0] == 0
    assert time.monotonic() - before < 20


def test_the_added_reading_runs_only_when_nothing_else_refuses(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[object] = []
    monkeypatch.setattr(guard, "nested", lambda *given: asked.append(given) or 0)

    assert _ask("cat ~/.codex/auth.json; (git stash)", folder)[0] == 2
    assert _ask(RESET, folder)[0] == 2
    assert asked == []
    assert _ask("(git stash)", folder)[0] == 0
    assert len(asked) == 1


@pytest.mark.parametrize("error", [MemoryError, RecursionError, KeyError, OSError])
def test_a_fault_in_the_added_reading_refuses(
    folder: Path, monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    def fault(_command: str) -> str:
        raise error

    monkeypatch.setattr(sys.modules["guard_nested"], "nested_refusal", fault)

    assert _ask("(git stash)", folder)[0] == 2
    assert "Split it" in _ask("ls; git push", folder)[1]


@pytest.mark.parametrize(
    "form",
    [
        'n="${n#"${n%%[![:space:]]*}"}"\nif a; then X; fi',
        'd="${1:-"${HOME}/a"}"\nfor f in a; do X; done',
        "if [[ -f a ]] then X; fi",
        "if ((1)) then X; fi",
        "while [[ -f a ]] do X; done",
        "for ((i=0;i<2;i++)) do X; done",
        "select f do X; done",
        "e=; $e# ; (X)",
        "cat <<'E'\n\tE\ncan't don't\nE\n(X)",
        'cat <<E"F"\nhi\nEF\n(X)',
        "(V a=(\n1) X)",
        "(>a\\; V X)",
    ],
)
def test_a_text_before_a_nested_command_does_not_hide_it(folder: Path, form: str) -> None:
    command = form.replace("X", RESET).replace("V ", _approved(""))

    assert _ask(command, folder)[0] == 2


@pytest.mark.parametrize("command", ["git -C $d reset --hard", "git -C $d stash"])
def test_a_value_with_a_space_is_read_as_one_word_too(folder: Path, command: str) -> None:
    assert _ask(f'd="my dir"; for f in a; do {command}; done', folder)[0] == 2
    assert _ask('d="my dir"; for f in a; do git -C $d status; done; git push', folder)[0] == 0


@pytest.mark.parametrize("line", ["echo a\\\\", "# C:\\tmp\\", "echo a\n# note \\\n"])
def test_an_approval_counts_after_a_line_that_joins_nothing(folder: Path, line: str) -> None:
    assert _ask(f"{line}\n{_approved(RESET)}", folder) == (0, "")


@pytest.mark.parametrize(
    "command",
    [
        'echo "${x:-don\'t}" ${#a[@]} $#; git push',
        "cat <<'E'\n\tE\n(git stash)\nE\ngit push",
        "cat <<A <<-B\na\nA\n\tb\n\tB\ngit push",
        "git commit -m \"$(cat <<'E'\nfix: don't push (a)\nE\n)\"; git push",
        "echo a # don't\ngit push",
    ],
)
def test_a_text_with_quotes_is_read_to_its_end(folder: Path, command: str) -> None:
    assert _ask(command, folder) == (0, "")


@pytest.mark.parametrize(
    "command",
    ["((a); b); " * 3000, "v0=aaaaaaaa; " + "".join(f'v{n + 1}="$v{n}$v{n}"; ' for n in range(20))],
    ids=["brackets", "values"],
)
def test_the_letter_limit_holds_without_the_clock(
    folder: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    monkeypatch.setattr(sys.modules["guard_nested"], "SECONDS", 1_000_000)

    assert "Split it into several commands" in _ask(command + "git push", folder)[1]


def test_the_arithmetic_pattern_matches_what_the_old_one_matched() -> None:
    old = re.compile(
        r"\$?\(\((?:(?![A-Za-z_]\w*[ \t]+-?[A-Za-z_./])[\w\s$+*/%<>=!&|^~?:;,()\[\]{}#.-])*?\)\)"
    )
    new = sys.modules["guard_memory"].ARITHMETIC
    parts = [
        "((",
        "))",
        "$((",
        "(",
        ")",
        "a",
        "ab1",
        "1a",
        " ",
        "\t",
        "-",
        "/",
        ".",
        "+",
        "\n",
        "'",
    ]
    chance = random.Random(48)
    for _ in range(900):
        text = "((" + "".join(chance.choices(parts, k=chance.randrange(1, 14))) + "))"
        found, known = new.match(text), old.match(text)
        assert (found and found[0]) == (known and known[0]), text


def test_every_agent_has_the_added_reading(folder: Path) -> None:
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "(git stash)"},
        "cwd": str(folder),
    }
    for checks in (guard.PRE_CHECKS, guard.CODEX_PRE_CHECKS, guard.COPILOT_PRE_CHECKS):
        assert guard.evaluate(checks, payload).code == 2
    other = tuple(check for check in guard.PRE_CHECKS if check.check_id != "discard-guard")
    assert guard.evaluate(other, payload).code == 0
