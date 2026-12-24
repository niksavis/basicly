from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.discard_guard_cases import FORCE, RESET, STASH, approved, ask, clean_folder


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return clean_folder(tmp_path, monkeypatch)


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
    command = form.replace("X", RESET).replace("V ", approved(""))

    assert ask(command, folder)[0] == 2


@pytest.mark.parametrize("command", ["git -C $d reset --hard", "git -C $d stash"])
def test_a_value_with_a_space_is_read_as_one_word_too(folder: Path, command: str) -> None:
    assert ask(f'd="my dir"; for f in a; do {command}; done', folder)[0] == 2
    assert ask('d="my dir"; for f in a; do git -C $d status; done; git push', folder)[0] == 0


@pytest.mark.parametrize(
    "form",
    [
        "if [[ -n a && -n b ]] then X; fi",
        "if [[ a ]] && [[ b ]] then X; fi",
        "if ((1)) && ((2)) then X; fi",
        "while [[ -n a || -n b ]] do X; done",
        "until [[ a ]] || [[ b ]] do X; done",
        "x=do; if [[ $x == do ]] then X; fi",
        "if a; then b; elif [[ a && b ]] then X; fi",
        "echo $(( x / y << 2 ))\n(X)\n2",
        "cat <<E\r\nE\n'\nE\r\n(X) #'",
        "((1))#'\n(X) #'",
        "echo `echo \\`X\\``",
        "echo `echo '`; (X); echo `'`",
        "cat <<B; x=$(\n(X)\n)\nbody\nB",
        'echo "${x#\'"\'}"; (X) #"',
        'echo "${x#\'}"; (X); echo "\'"',
        "f(){X}; f",
        'echo "${x#\'}"; (X); echo "\'}"',
        "echo ${ X; }",
        "`V X`",
        "{V X}",
    ],
)
def test_a_form_that_the_shell_reads_in_its_own_way_does_not_hide_a_command(
    folder: Path, form: str
) -> None:
    command = form.replace("X", RESET).replace("V ", approved(""))

    assert ask(command, folder)[0] == 2


@pytest.mark.parametrize(
    "text",
    [
        "echo $(",
        "echo `",
        'echo "a; ',
        "echo 'a; ",
        "echo ${a; ",
        "cat <<E\nx\n",
        "cat <<E'O'F\n",
        'cat <<E"F"\nE\n',
    ],
)
def test_a_text_that_does_not_close_is_refused(folder: Path, text: str) -> None:
    assert "Split it into several commands" in ask(text + "git push", folder)[1]
    assert ask(text + "git status", folder)[0] == 0


@pytest.mark.parametrize(
    "text",
    [
        'v="${v%\'"\'}"; v="${v#\'"\'}"',
        'v="${v//\'"\'/}"',
        "echo ${x//$'\\''/}; echo 'a'",
        "n=$(( size / 2 << 1 )); m=$((1<<2))",
        'echo `date` "`echo \\"a\\"`"',
        "cat <<E\r\nit's\r\nE\r",
        "echo a\r",
        "cat <<B; x=$(\nls\n)\nit's\nB",
    ],
)
def test_valid_shell_text_before_a_push_passes(folder: Path, text: str) -> None:
    assert ask(f"{text}\ngit push", folder) == (0, "")
    assert ask(f"{text}\n{approved(RESET)}", folder)[0] == 0


@pytest.mark.parametrize("command", [RESET, STASH, FORCE, "(git stash)"])
@pytest.mark.parametrize(
    "shell",
    [
        "bash -euo pipefail -c",
        "bash -euxo pipefail -c",
        "bash -eo pipefail -c",
        "bash -eO extglob -c",
        "bash -eo pipefail -uo posix -c",
        "bash -ceuo pipefail",
        "zsh -eo pipefail -c",
        "zsh -eO -c",
        "zsh -cO",
        "timeout 60 bash -euo pipefail -c",
        "bash +eo pipefail -c",
        "bash -euoc pipefail",
        "bash -ec -o pipefail",
        "bash -euo -x pipefail -c",
        "bash -c -e",
        "bash --rcfile a -c",
        "nocorrect bash -c",
        "coproc bash -c",
    ],
)
def test_an_option_group_with_a_value_does_not_hide_the_script(
    folder: Path, shell: str, command: str
) -> None:
    assert ask(f"{shell} 'cd a && {command}'", folder)[0] == 2
    assert ask(f"{shell} 'git status'", folder) == (0, "")


def test_an_option_group_keeps_approvals_and_script_files(folder: Path) -> None:
    assert ask(f"bash -euo pipefail -c '{approved(RESET)}'", folder) == (0, "")
    assert ask(f"bash -euo pipefail a.sh -c '{RESET}'", folder) == (0, "")


@pytest.mark.parametrize("script", ["x=a", "for x in a b; do echo $x; done"])
def test_the_script_of_an_option_group_keeps_its_variables(folder: Path, script: str) -> None:
    command = f"x=stash; bash -euo pipefail -c '{script}'; for f in a; do git $x; done"

    assert ask(command, folder)[0] == 2


@pytest.mark.parametrize(
    "command",
    [
        "p=powershell.exe; bash -euo pipefail -c 'p=ls; echo a'; $p -File a.ps1",
        "cat > a.sh <<'E'\npowershell.exe -File a.ps1\nE\nzsh -eO a.sh -c 'ls'",
        "T=releases; bash -euo pipefail -c 'T=a; echo $T'; gh api -X DELETE repos/a/b/$T/assets/1",
        "zsh -cO 'gh api -X DELETE repos/a/b \\' ' -X GET'",
        "zsh -cO 'git clean -fd \\' ' --dry-run'",
    ],
)
def test_the_script_of_an_option_group_changes_nothing_for_other_guards(
    folder: Path, command: str
) -> None:
    assert ask(command, folder)[0] == 2


@pytest.mark.parametrize(
    "form",
    ["nocorrect X", "noglob X", "coproc X", "coproc { X; }", "for f in a; do nocorrect X; done"],
)
def test_a_word_before_a_command_does_not_hide_it(folder: Path, form: str) -> None:
    assert ask(form.replace("X", RESET), folder)[0] == 2
    assert ask(form.replace("X", "git status"), folder) == (0, "")


def test_an_approval_never_counts_for_another_command(folder: Path) -> None:
    command = f"x='a b'\n(git -C $x reset --hard)\n{approved(RESET)}"

    assert ask(command, folder)[0] == 2


def test_each_level_of_wrappers_counts_the_words(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys.modules["guard_nested"], "SECONDS", 1_000_000)
    command = "sudo " * 400 + "a=b " * 14_000 + "\ngit push"

    assert "Split it into several commands" in ask(command, folder)[1]


@pytest.mark.parametrize("line", ["echo a\\\\", "# C:\\tmp\\", "echo a\n# note \\\n"])
def test_an_approval_counts_after_a_line_that_joins_nothing(folder: Path, line: str) -> None:
    assert ask(f"{line}\n{approved(RESET)}", folder) == (0, "")
    assert ask(f"{line}\n{approved(RESET)} # note", folder) == (0, "")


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
    assert ask(command, folder) == (0, "")
