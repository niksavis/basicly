from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
sys.path.insert(0, str(HOOKS))
simple_commands = importlib.import_module("guard_words").simple_commands


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("a b; c | d && e & f", [["a", "b"], ["c"], ["d"], ["e"], ["f"]]),
        ("a \\\n  b", [["a", "b"]]),
        ("a 'b c' \"d e\" f\\ g", [["a", "b c", "d e", "f g"]]),
        ("x=$(a b)", [["a", "b"]]),
        ("a c/$(b)/d", [["b"], ["a", "c/$()/d"]]),
        ("a `b` c", [["b"], ["a", "$()", "c"]]),
        ("(a; b)", [["a"], ["b"]]),
        ("if a; then b; fi", [["a"], ["b"], ["fi"]]),
        ("f() { a; }", [["f"], ["a"]]),
        ("case $x in y) a ;; esac", [["case", "$x", "in", "y"], ["a"], ["esac"]]),
        ("a 2>/dev/null b >&2 c", [["a", "b", "c"]]),
        ("a # don't\nb", [["a"], ["b"]]),
        ("a <<'E F'\nx\nE F\nc", [["a"], ["c"]]),
        ("cat <<'EOF'\na $(b)\nEOF\nc", [["cat"], ["c"]]),
        ("cat <<EOF\na $(b)\nEOF\nc", [["cat"], ["b"], ["c"]]),
        ("bash <<'EOF'\na\nEOF", [["bash"], ["a"]]),
        ("cat <<<'a b'\nc", [["cat"], ["c"]]),
        ("bash <<<'a b'", [["bash"], ["a", "b"]]),
        ("v=1; a $v ${v} '$v' $w", [["a", "1", "1", "$v", "$w"]]),
        ("v=1; v=2; a $v", [["a", "$v"]]),
        ("timeout 5 bash -c 'a b'", None),
        ("a $'it\\'s'; b", [["a", "it's"], ["b"]]),
        ("x=(b 'c d'); a \"${x[@]}\" e", [["a", "b", "c d", "e"]]),
        ("$((\n 1 << 2\n)); a", [["$()"], ["a"]]),
        ("y=${x%%'}'*}; a", [["a"]]),
        ("bash x; cat <<'EOF'\na\nEOF", [["bash", "x"], ["cat"]]),
        ("cat <<'EOF' | bash\na\nEOF", [["cat"], ["bash"], ["a"]]),
        ("cat > x.sh <<'EOF'\na\nEOF\nbash x.sh", [["cat"], ["bash", "x.sh"], ["a"]]),
        ("cat > x.sh <<'EOF' && ./x.sh\na\nEOF", [["cat"], ["./x.sh"], ["a"]]),
        (
            "cat > x.sh <<'EOF'\na\nEOF\nbash -euo pipefail x.sh",
            [["cat"], ["bash", "-euo", "pipefail", "x.sh"], ["a"]],
        ),
        ('x=(b); x=(c); x+=(d); a "${x[@]}"', [["a", "c", "d"]]),
        ("bash -c \"$(cat <<'EOF'\na b\nEOF\n)\"", None),
        ("find . -exec a b \\;", None),
        ("parallel a b ::: 1 2", None),
        ("watch -n 5 'a b'", None),
        ("trap 'a b' EXIT", None),
        ("time -p a b", None),
        ("sudo -u me a b", [["sudo", "-u", "me", "a", "b"], ["a", "b"]]),
        ("eval 'a b'", [["eval", "a b"], ["a", "b"]]),
    ],
)
def test_a_command_is_read_as_the_shell_reads_it(
    command: str, expected: list[list[str]] | None
) -> None:
    found = simple_commands(command)

    if expected is None:
        assert found[-1] == ["a", "b"]
    else:
        assert found == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("1 | % {a b}", [["1"], ["%"], ["a", "b"]]),
        ("a {x}/{y}", [["a"], ["x"], ["/{y}"]]),
        ("1 | %{a b}", [["1"], ["%"], ["a", "b"]]),
        ("try{a}catch{ b }", [["try"], ["a"], ["catch"], ["b"]]),
        ("$r=(a b)", [["a", "b"], ["$()"]]),
        ("a stash@{0} @{x=1}", [["a", "stash@{0}", "@{x=1}"]]),
        ("a r/{x}/{y}", [["a", "r/{x}/{y}"]]),
        ("$b = @'\ndon't\n'@\na", [["don't"], ["a"]]),
        ("<#\n don't\n#>\na", [["a"]]),
        ("$r += a b", [["a", "b"]]),
        ("pwsh -Command 'a b'", [["pwsh", "-Command", "a b"], ["a", "b"]]),
    ],
)
def test_powershell_blocks_strings_and_comments_are_read(
    command: str, expected: list[list[str]]
) -> None:
    assert simple_commands(command, powershell=True) == expected


def test_powershell_reads_a_backtick_as_its_escape_and_a_backslash_as_text() -> None:
    assert simple_commands("a `\n b C:\\x\\y", powershell=True) == [["a", "b", "C:\\x\\y"]]


@pytest.mark.parametrize("command", ["", "'", '"', "$(", "`", "\\", "<<", "<<E", "${", "((", ")"])
def test_a_command_that_is_cut_off_does_not_crash(command: str) -> None:
    assert isinstance(simple_commands(command), list)
