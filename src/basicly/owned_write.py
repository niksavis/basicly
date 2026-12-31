from __future__ import annotations

import inspect
import json
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from basicly import mirror, owned_store, re_record, redact, tracker_argv, tracker_usage
from basicly.owned_store import TrackerDivergenceError

OWNED_PROVENANCE = "engine"


def ledger_git_rules() -> tuple[str, ...]:
    globs = (
        owned_store.packaged_constant("ledger_files", name) for name in ("LOG_GLOB", "PENDING_GLOB")
    )
    return tuple(f"{glob} -text merge=union" for glob in globs)


def _template(repo_root: Path) -> Any:
    return owned_store.kit(repo_root, "templates").load(owned_store.ledger_dir(repo_root))


def resolved_actor(repo_root: Path) -> str:
    return str(owned_store.kit(repo_root, "writers").writer_class(os.environ))


def _origin(repo_root: Path, events: Any) -> dict[str, str]:
    if "session" not in inspect.signature(events.append).parameters:
        return {}
    session = owned_store.kit(repo_root, "vault_session").session_of(os.environ)
    return {"session": redact.redact_committed(session)}


def _stamped(drafts: Sequence[Any]) -> list[Any]:

    return [
        replace(
            draft,
            payload={
                **draft.payload,
                owned_store.packaged_kit("ledger_keys").PROVENANCE_KEY: OWNED_PROVENANCE,
            },
        )
        for draft in drafts
    ]


def _current_labels(kit_module: Any, ledger: Path, record: str) -> list[str]:
    if not ledger.is_dir():
        return []
    state = kit_module.events.fold(kit_module.events.read_events(ledger)[0]).records.get(record)
    held = state.fields.get(tracker_argv.LABELS_FIELD) if state is not None else None
    return list(tracker_argv.labels_of(held))


def _resolve_labels(kit_module: Any, ledger: Path, args: Sequence[str]) -> list[str]:

    pairs = tracker_argv.flag_pairs(args, tracker_argv.VALUE_FLAGS["update"])
    if not any(flag in tracker_argv.UPDATE_LABEL_FLAGS for flag, _ in pairs):
        return list(args)
    records = tracker_argv.positionals(args, tracker_argv.VALUE_FLAGS["update"])[1:]
    if not records:
        raise TrackerDivergenceError(f"update names no issue to label: {' '.join(args)}")
    if len(records) != 1:
        raise TrackerDivergenceError(
            f"a label write accumulates against one record's own set, and "
            f"{' '.join(args)} names {len(records)}; issue one write per record"
        )
    labels = _current_labels(kit_module, ledger, records[0])
    for flag, value in pairs:
        adding = tracker_argv.UPDATE_LABEL_FLAGS.get(flag)
        if adding is None:
            continue
        for name in (part.strip() for part in value.split(tracker_argv.LABEL_SEPARATOR)):
            if not name:
                continue
            if adding and name not in labels:
                labels.append(name)
            elif not adding and name in labels:
                labels.remove(name)
    stripped = tracker_argv.without_flags(
        args, tracker_argv.UPDATE_LABEL_FLAGS, tracker_argv.VALUE_FLAGS["update"]
    )
    return [*stripped, "--labels", tracker_argv.LABEL_SEPARATOR.join(labels)]


def _refuse_a_write_that_records_nothing(args: Sequence[str], drafts: Sequence[Any]) -> None:

    if drafts or (args and args[0] in mirror.UNMIRRORED_WRITES):
        return
    raise TrackerDivergenceError(
        f"{' '.join(args)} states nothing the ledger can record, so no event was appended; "
        f"name what should change, because the seam would otherwise report it as recorded"
    )


def refuse_a_write_to_an_absent_record(
    kit_module: Any, ledger: Path, subject: str, drafts: Sequence[Any]
) -> None:

    if not drafts:
        return
    events = kit_module.events
    held = events.fold(events.read_events(ledger)[0]).records if ledger.is_dir() else {}
    missing = [record for record in dict.fromkeys(d.record for d in drafts) if record not in held]
    if missing:
        raise TrackerDivergenceError(
            f"{subject} names a record the ledger does not hold: {', '.join(missing)}. "
            f"Accepting it would fold that id into existence rather than write to anything, "
            f"so check it against `basicly tracker show {missing[0]}`"
        )


def _refuse_a_retraction_of_an_absent_edge(
    kit_module: Any, repo_root: Path, ledger: Path, drafts: Sequence[Any]
) -> None:

    retractions = [draft for draft in drafts if draft.kind == kit_module.events.KIND_EDGE_RETRACTED]
    if not retractions:
        return
    edges = owned_store.kit(repo_root, "edges")
    ledger_keys = owned_store.packaged_kit("ledger_keys")
    views = kit_module.views_from_events(kit_module.read_ledger(ledger)) if ledger.is_dir() else {}
    for draft in retractions:
        target, edge_type = draft.payload[ledger_keys.EDGE_TO], draft.payload[ledger_keys.EDGE_TYPE]
        edges.refuse_retraction(views, draft.record, target, edge_type)


def _admitted(
    repo_root: Path,
    args: Sequence[str],
    kit_module: Any,
    repeat: bool,
    read_ledger: Path | None = None,
) -> list[Any]:
    events = kit_module.events
    ledger = read_ledger if read_ledger is not None else owned_store.ledger_dir(repo_root)
    template = owned_store.kit(repo_root, "templates").load(ledger)
    drafts = mirror.drafts(kit_module, _resolve_labels(kit_module, ledger, args), "")
    _refuse_a_write_that_records_nothing(args, drafts)
    refuse_a_write_to_an_absent_record(kit_module, ledger, " ".join(args), drafts)
    _refuse_a_retraction_of_an_absent_edge(kit_module, repo_root, ledger, drafts)
    held = events.fold(events.read_events(ledger)[0]).records if ledger.is_dir() else {}
    holders = owned_store.kit(repo_root, "holders")
    if read_ledger is None:
        drafts = holders.claimed_by(held, drafts, holders.chosen_holder(repo_root, os.environ))
    holders.refuse(held, drafts)
    owned_store.kit(repo_root, "review").refuse(
        held,
        drafts,
        resolved_actor(repo_root),
        template,
        found=kit_module.read_ledger(ledger),
    )
    stamped = _stamped(drafts)
    owned_store.kit(repo_root, "values").refuse(events, stamped, template)
    if read_ledger is not None:
        return stamped
    return owned_store.kit(repo_root, "recurrence").at_the_generation_this_write_needs(
        events, ledger, stamped, repeat=repeat, redact=redact.redact_committed
    )


def check_close(repo_root: Path, record: str, reason: str) -> None:
    kit_module = owned_store.kit(repo_root)
    events = kit_module.events
    args = ["close", record, "--reason", reason]
    try:
        adapter, ledger, context, target = _write_admission(repo_root)
        with _locked(events, adapter, ledger, context):
            source = ledger if target is not None else None
            drafts = _admitted(repo_root, args, kit_module, False, source)
            if target is not None:
                adapter._vault_refused(target, ledger, drafts)
    except (events.LedgerError, OSError, ValueError) as exc:
        raise TrackerDivergenceError(f"completion admission for {record} refused: {exc}") from exc


def _write_admission(repo_root: Path) -> tuple[Any, Path, Any, Any]:
    commands = owned_store.kit(repo_root, "commands")
    adapter = commands.vault_write
    context = adapter.WriteContext(redact.redact_committed, commands.events.wall_clock())
    ledger = owned_store.ledger_dir(repo_root)
    admit = getattr(adapter, "admission", None)
    if not callable(admit):
        return adapter, ledger, context, None
    admitted: Any = admit(ledger, context, os.environ)
    ledger, context = admitted
    return adapter, ledger, context, context.target


@contextmanager
def _locked(events: Any, adapter: Any, ledger: Path, context: Any) -> Iterator[Any]:
    target = getattr(context, "target", None)
    renew = getattr(adapter, "renew", None)
    with events.LedgerLock(ledger) as lock:
        if target is not None and callable(renew):
            renew(target, context.source, ledger)
        yield lock


def land_drafts(repo_root: Path, drafts: Sequence[Any], what: str) -> None:
    kit_module = owned_store.kit(repo_root)
    events = kit_module.events
    adapter, ledger, context, target = _write_admission(repo_root)
    with _locked(events, adapter, ledger, context) as lock:
        refuse_a_write_to_an_absent_record(kit_module, ledger, what, drafts)
        if target is not None:
            adapter.land(adapter.Write(ledger, context, lock, os.environ), drafts)
            return
        events.append(
            ledger,
            drafts,
            redact=redact.redact_committed,
            held_lock=lock,
            **_origin(repo_root, events),
        )


def append(repo_root: Path, args: Sequence[str]) -> tuple[list[Any], list[Any]]:

    if args and args[0] in tracker_usage.PROCESS_WRITES:
        if len(args) != 4 or args[2] != "--evidence":
            raise TrackerDivergenceError("review and confirm take <id> --evidence <JSON>")
        commands = owned_store.kit(repo_root, "commands")
        clock = commands.events.wall_clock()
        context = commands.vault_write.WriteContext(redact.redact_committed, clock)
        try:
            landed = commands.record_process(
                owned_store.ledger_dir(repo_root),
                args[1],
                json.loads(args[3]),
                completed=args[0] == "confirm",
                redact=context,
            )
        except (commands.events.LedgerError, ValueError, OSError) as exc:
            raise TrackerDivergenceError(str(exc)) from exc
        return list(landed), landed
    args, repeat = re_record.read_the_seams_own_flags(args)
    kit_module = owned_store.kit(repo_root)
    events = kit_module.events
    try:
        adapter, ledger, context, target = _write_admission(repo_root)
        with _locked(events, adapter, ledger, context) as lock:
            source = ledger if target is not None else None
            stamped = _admitted(repo_root, args, kit_module, repeat, source)
            if source is not None:
                write = adapter.Write(ledger, context, lock, os.environ)
                landed = adapter.land(write, stamped, repeat=repeat)
            else:
                landed = events.append(
                    ledger,
                    stamped,
                    actor=resolved_actor(repo_root),
                    redact=redact.redact_committed,
                    held_lock=lock,
                    **_origin(repo_root, events),
                )
            return stamped, landed
    except (events.LedgerError, OSError, ValueError) as exc:
        raise TrackerDivergenceError(
            f"{' '.join(args)} did not reach the owned ledger: {exc}"
        ) from exc


def create(repo_root: Path, args: Sequence[str]) -> str:

    kit_module = owned_store.kit(repo_root)
    events = kit_module.events
    parent = dict(tracker_argv.flag_pairs(args, tracker_argv.VALUE_FLAGS["create"])).get(
        "--parent", ""
    )
    adapter, ledger, context, target = _write_admission(repo_root)
    prefix = (
        target.prefix
        if target is not None
        else owned_store.tracker_prefix(repo_root)
        if not parent
        else None
    )
    if not parent and not prefix:
        name = owned_store.kit(repo_root, "settings").derived_prefix(repo_root.name)
        raise TrackerDivergenceError(
            f"a create with no --parent needs an id prefix and this repository declares "
            f"none in {owned_store.PREFIX_HOME}: run "
            f"`{owned_store.set_prefix_command(name)}`, or name a parent. "
            f"{' '.join(args)} would otherwise have to guess a namespace no read would "
            f"find again"
        )
    try:
        with _locked(events, adapter, ledger, context) as lock:
            minted = set(events.fold(events.read_events(ledger)[0]).records)
            record = (
                events.ids.next_child_id(parent, minted)
                if parent
                else events.ids.mint_root_id(events.ids.validate_prefix(prefix or ""), minted)
            )
            drafts = mirror.drafts(kit_module, args, json.dumps({"id": record}))
            if target is not None:
                adapter.land(adapter.Write(ledger, context, lock, os.environ), _stamped(drafts))
                return record
            found = events.read_events(ledger)[0]
            owned_store.kit(repo_root, "review").refuse(
                events.fold(found).records,
                drafts,
                resolved_actor(repo_root),
                _template(repo_root),
                found=found,
            )
            owned_store.kit(repo_root, "values").refuse(events, drafts, _template(repo_root))
            events.append(
                ledger,
                _stamped(drafts),
                actor=resolved_actor(repo_root),
                redact=redact.redact_committed,
                held_lock=lock,
                **_origin(repo_root, events),
            )
    except (events.LedgerError, OSError, ValueError) as exc:
        raise TrackerDivergenceError(
            f"{' '.join(args)} did not reach the owned ledger: {exc}"
        ) from exc
    return record
