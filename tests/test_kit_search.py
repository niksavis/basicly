from __future__ import annotations

import argparse
import json
import random
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from tests.test_kit_vault_share import _machine, bare, vault_queue
from tests.test_kit_vault_view import _carry, _ev, _load, _push, _record

__all__ = ["bare"]

search = _load("basicly_tracker_kit_search", "search.py")
cli = _load("tracker_cli_search", "cli.py")
vault_pending = search._load("vault_pending")
vault_clone = search._load("vault_clone")
search_match = search.search_match
search_log = search.search_log
WORDS = ("Straße", "GRÖSSE", "naïve", "ﬁnal", "Kelvin K", 'say "hi"', "a\\b", "tab\there", "İzmir")
PLAIN = ("alpha", "Beta", "gamma delta", "line\nbreak", "42", "x-ray", "日本")
ASKED = (
    *("strasse", "STRASSE", "größe", "grösse", "NAÏVE", "final", "kelvin k", "k", '"kelvin k"'),
    *('"hi"', "a\\b", "tab here", '"tab here"', '"line break"', "alpha beta", '"beta alpha"'),
    *(
        "日本",
        "日",
        "izmir",
        "i̇zmir",
        "u00",
        "title",
        "ledger",
        "acme-r3",
        "r3",
        "r3 alpha",
        "x-ray 42",
    ),
)


def _ask(clone: Any, *words: str, project: str = "") -> dict[str, Any]:
    wanted = search_match.terms(words)
    return search._in_vault(clone, search.Scope(project, "acme"), wanted, time.time)


def _ids(report: dict[str, Any]) -> list[str]:
    return [hit["id"] for hit in report["hits"]]


def _all(clone: Any, monkeypatch: pytest.MonkeyPatch, words: str) -> set[str]:
    with monkeypatch.context() as patched:
        patched.setattr(search, "SHOWN", 10_000)
        report = _ask(clone, words)
    assert report["found"] == len(report["hits"])
    assert report["more"] == 0
    return set(_ids(report))


def _slow(clone: Any, words: str) -> set[str]:
    want = vault_pending.vault_view.Want("acme", all_projects=True)
    folder = vault_pending.present(clone, want, clock=time.time)
    texts: dict[str, list[str]] = {}
    gone = set()
    for event in search.events.read_events(folder)[0]:
        kept = texts.setdefault(event.record, [event.record])
        payload = event.payload
        if event.kind == "tombstone":
            gone.add(event.record)
        elif event.kind == "created":
            kept += [str(value) for value in payload.values()]
        elif event.kind == "field":
            kept.append(str(payload["value"]))
        elif event.kind in {"note", "comment"}:
            kept.append(str(payload["text"]))
    folded = {record: [search_match.folded(one) for one in held] for record, held in texts.items()}
    return {
        record
        for record, held in folded.items()
        if record not in gone
        and all(
            any(term in one for one in held[1:]) or term in {held[0], held[0].partition("-")[2]}
            for term in search_match.terms([words])
        )
    }


def _invented(seed: int) -> list[dict[str, object]]:
    pick = random.Random(seed)
    made: list[dict[str, object]] = []
    for number in range(40):
        record = f"{pick.choice(('acme', 'other'))}-r{number}"

        def text() -> str:
            return " ".join(pick.choices((*WORDS, *PLAIN), k=pick.randint(1, 4)))

        made += [_ev(record, "created", {"title": text(), "issue_type": "task"})]
        made += [_ev(record, "status", {"status": pick.choice(("open", "closed"))}, 2)]
        made += [_ev(record, "field", {"name": "description", "value": text()}, 3)]
        made += [_ev(record, "comment", {"text": text()}, 4)]
        if pick.random() < 0.1:
            made += [_ev(record, "tombstone", {"reason": "made by mistake"}, 5)]
    return made


@pytest.mark.parametrize("seed", [1, 2])
def test_the_search_finds_what_a_reader_of_every_line_finds(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch, seed: int
) -> None:
    _push(tmp_path, bare, "m1", _carry(_invented(seed)))
    clone, state = _machine(tmp_path, bare, "reader")
    vault_pending.present(clone, vault_pending.vault_view.Want("acme"), clock=time.time)
    waiting = _record("acme-late", description="Straße alpha")
    vault_queue.write(
        clone, _carry(waiting), state=state, origin=vault_queue.Origin("s1", False, time.time)
    )

    found = {words: _all(clone, monkeypatch, words) for words in ASKED}

    assert found == {words: _slow(clone, words) for words in ASKED}
    assert _ask(clone, "alpha")["searched"].startswith(f"{len(_slow(clone, ''))} open and closed")
    assert found["strasse"]
    assert "acme-late" in found["strasse"]
    assert _ids(_ask(clone, "acme-late")) == ["acme-late"]


def _created(record: str, title: str, **fields: object) -> dict[str, object]:
    return _ev(record, "created", {"title": title, "issue_type": "task", **fields})


def _reader(tmp_path: Path, bare: Path, made: list[dict[str, object]]) -> Any:
    _push(tmp_path, bare, "m1", _carry(made))
    return _machine(tmp_path, bare, "reader")[0]


def test_the_best_match_stands_first_and_the_answer_counts_the_rest(
    tmp_path: Path, bare: Path
) -> None:
    made = [_created(f"acme-c{number}", "other work") for number in range(12)]
    made += [
        _ev(f"acme-c{number}", "comment", {"text": "the launcher was replaced"}, 2)
        for number in range(12)
    ]
    made += [_created("acme-t1", "Replaced launcher"), _created("acme-f1", "x", notes="a launcher")]
    clone = _reader(tmp_path, bare, made)

    report = _ask(clone, "launcher", "replaced")

    assert _ids(report)[0] == "acme-t1"
    assert (report["found"], len(report["hits"]), report["more"]) == (13, 10, 3)
    assert "acme-f1" not in _ids(report)


def test_what_a_record_says_now_stands_before_a_newer_comment(tmp_path: Path, bare: Path) -> None:
    made = [_created("acme-a1", "one", description="a needle")]
    made += [_created("acme-b1", "two"), _ev("acme-b1", "comment", {"text": "a needle"}, 5)]
    made += [_created("acme-c1", "three"), _ev("acme-c1", "comment", {"text": "a needle"}, 4)]
    clone = _reader(tmp_path, bare, made)

    assert _ids(_ask(clone, "needle")) == ["acme-a1", "acme-b1", "acme-c1"]


@pytest.mark.parametrize(
    ("asked", "note"),
    [
        ("LAUNCHER", ""),
        ("launch", ""),
        ('"launcher was replaced"', ""),
        ("pre push", ""),
        ("pre-push", ""),
        ("launchers", "instead"),
        ("Pre-Pushes", "instead"),
        ('"replaced launchers"', "instead"),
        ("pre_push", "instead"),
        ("patches", ""),
        ("entries", "instead"),
        ("prepush", "nothing"),
    ],
)
def test_one_remembered_word_leads_to_the_record_or_to_what_to_try(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], asked: str, note: str
) -> None:
    ledger = tmp_path / "ledger"
    title = "The Launcher was\nreplaced at the pre-push, each entry patches it"
    for made in (title, "other work"):
        assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", made]) == 0
    capsys.readouterr()

    assert cli.main(["search", str(ledger), asked]) == 0
    report = json.loads(capsys.readouterr().out)

    assert report["found"] == (0 if note == "nothing" else 1)
    assert {"instead", "nothing"} & report.keys() == ({note} if note else set())
    if note == "nothing":
        assert report["nothing"].endswith(search.HINT)


def test_a_few_hits_for_a_long_form_name_the_shorter_form(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    for made in ("all launchers", "one launcher"):
        assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", made]) == 0
    capsys.readouterr()

    assert cli.main(["search", str(ledger), "launchers"]) == 0

    report = json.loads(capsys.readouterr().out)
    assert (report["found"], report["try"]) == (1, "a shorter form may find more: launcher")


def test_a_hit_says_where_and_when_its_line_was_written(tmp_path: Path, bare: Path) -> None:
    long = "start " * 60 + "the needle lies here " + "end " * 60
    made = [_created("acme-a1", "Haystack"), _ev("acme-a1", "status", {"status": "closed"}, 2)]
    made += [_ev("acme-a1", "field", {"name": "description", "value": "first straw"}, 3)]
    made += [_ev("acme-a1", "field", {"name": "description", "value": "second"}, 4)]
    made += [_ev("acme-a1", "comment", {"text": long}, 5)]
    clone = _reader(tmp_path, bare, made)

    (hit,) = _ask(clone, "needle")["hits"]
    (old,) = _ask(clone, "straw")["hits"]

    line = hit.pop("line")
    assert hit == {
        "id": "acme-a1",
        "title": "Haystack",
        "state": "closed",
        "date": "2026-11-12T00:00:05Z",
        "in": "comment",
        "time": "2026-11-12T00:00:05Z",
    }
    assert "the needle lies here" in line
    assert len(line) < 200
    assert (old["in"], old["time"]) == ("old description", "2026-11-12T00:00:03Z")


def test_a_write_that_is_not_shared_yet_is_found_and_marked(tmp_path: Path, bare: Path) -> None:
    _push(tmp_path, bare, "m1", _carry([_created("acme-a1", "shared needle")]))
    clone, state = _machine(tmp_path, bare, "reader")
    assert _ids(_ask(clone, "needle")) == ["acme-a1"]
    late = [_created("acme-b1", "late needle"), _ev("acme-b1", "status", {"status": "open"}, 2)]
    origin = vault_queue.Origin("s1", False, time.time)
    vault_queue.write(clone, _carry(late), state=state, origin=origin)

    hits = {hit["id"]: hit.get("sharing") for hit in _ask(clone, "needle")["hits"]}

    assert hits == {"acme-a1": None, "acme-b1": "pending"}


def test_one_project_limits_the_search_and_an_unknown_one_is_refused(
    tmp_path: Path, bare: Path
) -> None:
    made = [_created("acme-a1", "a needle"), _created("other-b1", "a needle")]
    clone = _reader(tmp_path, bare, made)

    assert set(_ids(_ask(clone, "needle"))) == {"acme-a1", "other-b1"}
    assert _ids(_ask(clone, "needle", project="other")) == ["other-b1"]
    with pytest.raises(ValueError, match="holds no project absent; it holds acme, other"):
        _ask(clone, "needle", project="absent")


@pytest.mark.parametrize("harm", ["deleted", "cut", "garbage", "one line lost"])
def test_a_damaged_stored_log_is_built_new_and_gives_the_same_answer(
    tmp_path: Path, bare: Path, capsys: pytest.CaptureFixture[str], harm: str
) -> None:
    clone = _reader(tmp_path, bare, [_created(f"acme-a{n}", f"needle {n}") for n in range(3)])
    before = _ask(clone, "needle")
    log = clone.folder / vault_clone.EVENTS_NAME
    held = log.read_bytes()
    assert capsys.readouterr().err.count(search.RENEWED) == 1
    assert _ask(clone, "needle") == before
    assert capsys.readouterr().err == ""
    if harm == "deleted":
        log.unlink()
    elif harm == "cut":
        log.write_bytes(held[: len(held) // 2])
    elif harm == "one line lost":
        log.write_bytes(b"".join(held.splitlines(keepends=True)[:-1]))
    else:
        log.write_bytes(held.replace(b"needle", b"nee\xff\n{", 1))

    after = _ask(clone, "needle")

    assert after == before
    assert after["found"] == 3
    assert log.read_bytes() == held
    assert capsys.readouterr().err.count(search.RENEWED) == 1


def test_a_warm_search_of_5000_records_parses_only_the_lines_near_a_match(
    tmp_path: Path, bare: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = [_created(f"acme-a{n}", f"title {n}", notes="words " * 8) for n in range(5000)]
    made += [_ev("acme-a7", "comment", {"text": "one rare needle"}, 2)]
    clone = _reader(tmp_path, bare, made)
    _ask(clone, "needle")
    logs: list[Any] = []

    class Counted(search_log.Log):
        def __init__(self, stream: Any, name: str) -> None:
            super().__init__(stream, name)
            logs.append(self)

    def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("a warm search started a program")

    monkeypatch.setattr(search_log, "Log", Counted)
    monkeypatch.setattr(subprocess, "Popen", refuse)

    report = _ask(clone, "needle")

    assert _ids(report) == ["acme-a7"]
    assert report["searched"].startswith("5000 ")
    assert len(logs) == 1
    assert len(logs[0].scan.owners) >= len(made)
    assert logs[0].lines_parsed <= 4


def test_encoded_data_in_an_artifact_is_not_searched(tmp_path: Path, bare: Path) -> None:
    body: dict[str, object] = {"artifact": "needle", "body": "needle " + "QUJDzzqq" * 60}
    made = [_created("acme-a1", "a picture"), _ev("acme-a1", "artifact", body, 2)]
    clone = _reader(tmp_path, bare, made)

    assert _ask(clone, "zzqq")["found"] == 0


@pytest.mark.parametrize("mark", sorted(search.writers.CLIENTS))
def test_a_session_behind_the_wall_searches_its_own_project_only(mark: str) -> None:
    def scope(**asked: Any) -> Any:
        given = {"project": None, "own_project": False, "all_projects": False} | asked
        return search.scope_of(argparse.Namespace(**given), "acme", {mark: "1"})

    assert scope().project == "acme"
    assert scope(project="acme").project == "acme"
    for asked in ({"all_projects": True}, {"project": "other"}):
        with pytest.raises(ValueError, match="searches its own project only"):
            scope(**asked)


def test_a_repository_without_a_vault_searches_its_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    for title in ("Größe of the launcher", "nothing here"):
        assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", title]) == 0
    capsys.readouterr()

    assert cli.main(["search", str(ledger), "GRÖSSE"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert cli.main(["search", str(ledger), "absent"]) == 0
    nothing = json.loads(capsys.readouterr().out)
    assert cli.main(["search", str(ledger), "--all-projects", "launcher"]) == 1

    assert [hit["title"] for hit in found["hits"]] == ["Größe of the launcher"]
    assert nothing["nothing"].startswith("no record holds absent; searched 2 open and closed")
    assert "no vault is configured here" in json.loads(capsys.readouterr().out)["refused"]


def test_a_damaged_local_ledger_is_an_error_and_never_nothing_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "ledger"
    assert cli.main(["create", str(ledger), "--prefix", "demo", "--title", "launcher"]) == 0
    capsys.readouterr()
    (log,) = ledger.glob("*.jsonl")
    log.write_bytes(log.read_bytes() + b"{broken\n")

    assert cli.main(["search", str(ledger), "absent"]) == 1
    assert "cannot be read" in json.loads(capsys.readouterr().out)["refused"]
