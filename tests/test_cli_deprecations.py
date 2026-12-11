from __future__ import annotations

from typing import TYPE_CHECKING

from basicly import cli

if TYPE_CHECKING:
    import pytest

ARGV: dict[tuple[str, ...], list[str]] = {
    ("loop", "supervise"): ["loop", "supervise", "acme-a1b2"],
    ("loop", "stop"): ["loop", "stop", "acme-a1b2", "--reason", "x"],
}

REPLACED = ("usage", "report")
UNREPLACED = ("status",)


def _assert_warns(path: tuple[str, ...], argv: list[str]) -> None:
    parser = cli._build_parser()
    warning = cli.deprecation_warning(parser.parse_args(argv))
    assert warning is not None
    assert warning.startswith(f"basicly {' '.join(path)}: deprecated")
    replacement = cli.DEPRECATED_COMMANDS[path]
    if not replacement:
        assert "no replacement is planned" in warning
        return
    assert f"`{replacement}`" in warning
    words = replacement.replace("<id>", "x").split()[1:]
    assert cli.deprecation_warning(parser.parse_args(words)) is None


def test_every_deprecated_command_has_an_invocation_here() -> None:
    assert set(ARGV) == set(cli.DEPRECATED_COMMANDS)


def test_every_deprecated_command_warns_and_names_a_replacement_that_parses() -> None:
    for path, argv in ARGV.items():
        _assert_warns(path, argv)


def test_a_deprecated_subcommand_names_its_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(cli.DEPRECATED_COMMANDS, REPLACED, "basicly usage outcomes")
    _assert_warns(REPLACED, list(REPLACED))


def test_a_deprecated_command_without_a_replacement_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(cli.DEPRECATED_COMMANDS, UNREPLACED, "")
    _assert_warns(UNREPLACED, list(UNREPLACED))


def test_a_wired_command_carries_no_warning() -> None:
    args = cli._build_parser().parse_args(["catalog", "list", "skill"])
    assert cli.deprecation_warning(args) is None


def test_the_warning_goes_to_stderr_before_the_command_runs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(cli.DEPRECATED_COMMANDS, REPLACED, "basicly usage outcomes")
    monkeypatch.setattr(cli, "_handlers", lambda: {"usage": lambda _args: 0})
    assert cli.main(list(REPLACED)) == 0
    captured = capsys.readouterr()
    assert captured.err.startswith("basicly usage report: deprecated")
    assert "basicly usage report" not in captured.out


def test_loop_supervise_prints_the_exact_deprecation_line() -> None:
    args = cli._build_parser().parse_args(["loop", "supervise", "acme-a1b2"])
    assert cli.deprecation_warning(args) == (
        "basicly loop supervise: deprecated, removed in a later release; "
        "use `basicly loop run <id>` instead"
    )


def test_loop_stop_prints_the_exact_deprecation_line() -> None:
    args = cli._build_parser().parse_args(["loop", "stop", "acme-a1b2", "--reason", "x"])
    assert cli.deprecation_warning(args) == (
        "basicly loop stop: deprecated, removed in a later release; no replacement is planned"
    )
