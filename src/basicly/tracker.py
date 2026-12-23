from __future__ import annotations

import contextlib
import contextvars
import json
import os
import time
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basicly import (
    checkout,
    comment_rows,
    owned_store,
    owned_write,
    redact,
    tracker_argv,
    tracker_usage,
)


class TrackerReadError(RuntimeError):
    pass


class TrackerWriteRefusedError(Exception):
    pass


_read_only: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "br_read_only", default=None
)


@contextlib.contextmanager
def read_only(reason: str) -> Iterator[None]:

    token = _read_only.set(reason)
    try:
        yield
    finally:
        _read_only.reset(token)


def _refuse_write_in_read_only(args: Sequence[str]) -> None:

    if _read_only.get() is None:
        return
    surface, _ = tracker_usage.split_invocation(list(args))
    access = tracker_usage.classify_access(surface)
    if access == "read":
        return
    named = surface or " ".join(args)
    _refuse_in_read_only(
        f"{named} is not classified, and unknown is not read: classify it in "
        "tracker_usage if it only reads"
        if access == "unclassified"
        else f"{named} writes"
    )


def _refuse_in_read_only(fault: str) -> None:

    reason = _read_only.get()
    if reason is None:
        return
    raise TrackerWriteRefusedError(f"{reason} must write nothing, but {fault}")


MODE_OWNED = owned_store.MODE_OWNED
TRACKER_MODES = owned_store.TRACKER_MODES
DEFAULT_TRACKER_MODE = owned_store.DEFAULT_TRACKER_MODE
KIT_TRACKER_DIR = owned_store.KIT_TRACKER_DIR
LEDGER_DIR = owned_store.LEDGER_DIR
SCHEDULER_KIT_MODULE = owned_store.SCHEDULER_KIT_MODULE
TrackerDivergenceError = owned_store.TrackerDivergenceError
TrackerModeUnknownError = owned_store.TrackerModeUnknownError
set_mode_reader = owned_store.set_mode_reader
tracker_mode = owned_store.tracker_mode
ledger_dir = owned_store.ledger_dir
kit = owned_store.kit

TEMPLATE_FILE = owned_store.TEMPLATE_FILE


def has_ledger(repo_root: Path) -> bool:
    return not tracker_absent(repo_root)


def present_ledger(repo_root: Path) -> Path:
    return owned_store.readable_ledger(repo_root)


def ledger_template(repo_root: Path) -> Any:

    ledger = ledger_dir(repo_root)
    if not (ledger / TEMPLATE_FILE).is_file():
        return None
    return kit(repo_root, "templates").load(ledger)


def set_ledger_prefix(repo_root: Path, prefix: str) -> None:

    kit(repo_root, "settings").write(ledger_dir(repo_root), "prefix", prefix)


def owed_of(repo_root: Path, record: str) -> dict[str, object]:
    return kit(repo_root, "record_view").owed_of(present_ledger(repo_root), record)


def ledger_events(repo_root: Path) -> tuple[list[Any], list[Any]]:
    return kit(repo_root, "events").read_events(present_ledger(repo_root))


def source_loss(repo_root: Path, record: str) -> list[dict]:
    loss = owned_store.packaged_kit("record_view").read_source_loss
    return loss(present_ledger(repo_root), record)


def confirmation_evidence(repo_root: Path, record: str) -> tuple[dict[str, Any], bool] | str:

    events = kit(repo_root, "events")
    process = kit(repo_root, "process_evidence")
    ledger = present_ledger(repo_root)
    found, quarantine = events.read_events(ledger)
    if quarantine:
        return f"confirmation for {record} refuses quarantined tracker evidence"
    state = events.fold(found).records.get(record)
    if state is None:
        return f"confirmation requires existing record {record}"
    template = kit(repo_root, "templates").load(ledger)
    report = process.confirmation_report(found, record, template=template)
    closing = bool(process.closing_owed(found, record, state.fields, template=template))
    return report, closing


def open_refusal(repo_root: Path, record: str) -> str:
    events = kit(repo_root, "events")
    found, quarantine = events.read_events(present_ledger(repo_root))
    if quarantine:
        return f"closing {record} refuses quarantined tracker evidence"
    state = events.fold(found).records.get(record)
    if state is None:
        return f"closing requires existing record {record}"
    status = str(state.status or "")
    return "" if status == "closed" else f"{record} is {status}, not closed"


def readiness(
    repo_root: Path,
    record: Mapping[str, object],
    template: Any,
    *,
    found: Sequence[Any] | None = None,
) -> tuple[tuple[str, ...], frozenset[str]]:

    shaping = kit(repo_root, "shaping")
    process = kit(repo_root, "process_evidence")
    if found is None:
        found = kit(repo_root, "events").read_events(present_ledger(repo_root))[0]
    identity = str(record.get("id") or record.get("record") or "")
    debt = process.readiness(found, identity, record, template=template)
    return _ready_fields(shaping, record, template, debt)


def _ready_fields(
    shaping: Any, record: Mapping[str, object], template: Any, debt: tuple[str, ...]
) -> tuple[tuple[str, ...], frozenset[str]]:
    required = (*shaping.required(record, template), *debt)
    return tuple(required), frozenset(shaping.refused(record, template=template, process=debt))


def readiness_many(
    repo_root: Path,
    records: Mapping[str, Mapping[str, object]],
    template: Any,
    *,
    found: Sequence[Any],
) -> dict[str, tuple[tuple[str, ...], frozenset[str]]]:
    shaping = kit(repo_root, "shaping")
    process = kit(repo_root, "process_evidence")
    batch = getattr(process, "readiness_many", None)
    debts: Any = (
        batch(found, records, template=template)
        if callable(batch)
        else {
            record: process.readiness(found, record, fields, template=template)
            for record, fields in records.items()
        }
    )
    return {
        record: _ready_fields(shaping, fields, template, debts[record])
        for record, fields in records.items()
    }


LEDGER_GLOBS = ("events-*.jsonl", "pending-*.jsonl")
HOLDERS_KIT_MODULE = "holders"
HOLDER_FIELD = "assignee"


def owned_record(repo_root: Path, issue_id: str) -> dict | None:

    try:
        if tracker_absent(repo_root):
            return None
        kit_module = kit(repo_root)
        found = kit_module.read_ledger(present_ledger(repo_root))
        ledger_fold = kit_module.events.fold(found)
        state = ledger_fold.records.get(issue_id)
        if state is None or state.tombstoned:
            return None
        views = kit_module.views_from_events(found)
    except READ_FAILURES as exc:
        raise read_refused(exc) from exc
    return _rendered(issue_id, state, views, ledger_fold.records, _reserved_keys())


def _reserved_keys() -> frozenset[str]:
    return frozenset(owned_store.packaged_kit("ledger_keys").RESERVED_KEYS)


def _rendered(
    issue_id: str,
    state: Any,
    views: Mapping[str, Any],
    states: Mapping[str, Any],
    reserved: frozenset[str],
) -> dict:

    record: dict = {key: value for key, value in state.fields.items() if key not in reserved}
    record["id"] = issue_id
    record["status"] = state.status or ""
    if tracker_argv.LABELS_FIELD in record:
        record[tracker_argv.LABELS_FIELD] = list(
            tracker_argv.labels_of(record[tracker_argv.LABELS_FIELD])
        )
    record["comments"] = [{"text": text} for text in state.comments]
    record.update(_edges(issue_id, views, states))
    return record


def _edges(issue_id: str, views: Mapping[str, Any], states: Mapping[str, Any]) -> dict[str, list]:

    view = views.get(issue_id)
    return {
        "dependencies": [
            {
                "id": edge.target,
                "dependency_type": edge.type,
                "status": _edge_status(views, edge.target),
                "title": _edge_title(states, edge.target),
            }
            for edge in (view.dependencies if view is not None else ())
        ],
        "dependents": [
            {
                "id": other,
                "dependency_type": edge.type,
                "status": held.status or "",
                "title": _edge_title(states, other),
            }
            for other, held in sorted(views.items())
            for edge in held.dependencies
            if edge.target == issue_id and not held.tombstoned
        ],
    }


def _edge_title(states: Mapping[str, Any], issue_id: str) -> str:
    return str(states[issue_id].fields.get("title", "")) if issue_id in states else ""


def _edge_status(views: Mapping[str, Any], issue_id: str) -> str:
    view = views.get(issue_id)
    return "unknown" if view is None else view.status or ""


COMMENT_TEXT_KEY = comment_rows.TEXT_KEY


_LOCK_CONTENTION = ("another writer holds", "went stale")


def _comments_add_argv(issue_id: str, body: str) -> list[str]:

    return ["comments", "add", issue_id, body]


_FIELD_FLAGS = {
    name: max(
        (flag for flag, held in tracker_argv.UPDATE_FIELD_FLAGS.items() if held == name), key=len
    )
    for name in set(tracker_argv.UPDATE_FIELD_FLAGS.values())
}


@dataclass(frozen=True)
class WriteReceipt:
    landed: tuple[str, ...]
    replayed: int

    def __bool__(self) -> bool:
        return self.replayed == 0


def _fact(kit_module: Any, event: Any) -> str:

    payload = dict(event.payload)
    kinds = kit_module.events
    if event.kind == kinds.KIND_FIELD:
        name = str(payload.get("name", ""))
        return f"{event.record} {_FIELD_FLAGS.get(name, name)}={payload.get('value')}"
    if event.kind == kinds.KIND_STATUS:
        return f"{event.record} --status={payload.get('status')}"
    return f"{event.record} {event.kind}"


def pending_shards(repo_root: Path) -> tuple[str, ...]:

    try:
        kit_module = kit(repo_root, "events")
    except TrackerDivergenceError:
        return ()
    return tuple(path.name for path in kit_module.pending_paths(ledger_dir(repo_root)))


def a_folded_record(repo_root: Path) -> str | None:

    try:
        kit_module = kit(repo_root, "events")
    except TrackerDivergenceError:
        return None
    ledger = ledger_dir(repo_root)
    for path in kit_module.pending_paths(ledger):
        found, _ = kit_module.read_events_from([path])
        for event in found:
            return str(event.record)
    return None


def fold_pending_shards(repo_root: Path) -> tuple[str, ...]:

    try:
        kit_module = kit(repo_root, "snapshot")
    except TrackerDivergenceError:
        return ()
    done = kit_module.compact(ledger_dir(repo_root))
    return tuple(path.name for path in done.shards)


def _refuse_a_write_the_store_did_not_keep(repo_root: Path, landed: list[Any]) -> None:

    kit_module = kit(repo_root)
    logs = kit_module.events.ledger_paths(present_ledger(repo_root))
    text = "".join(path.read_text(encoding="utf-8") for path in logs)
    lost = [event for event in landed if f'"id":"{event.id}"' not in text]
    if not lost:
        return
    raise TrackerDivergenceError(
        f"the ledger does not hold what it just accepted: "
        f"{', '.join(_fact(kit_module, event) for event in lost)} — the append returned "
        f"{len(landed)} event(s) and a re-read of the log finds {len(landed) - len(lost)}, "
        f"so another process is rewriting it and nothing here is recorded"
    )


def _appended(repo_root: Path, args: list[str]) -> WriteReceipt:
    stamped, landed = owned_write.append(repo_root, args)
    _refuse_a_write_the_store_did_not_keep(repo_root, landed)
    kit_module = kit(repo_root)
    return WriteReceipt(
        landed=tuple(_fact(kit_module, event) for event in landed),
        replayed=len(stamped) - len(landed),
    )


def write(repo_root: Path, args: list[str]) -> WriteReceipt:

    _refuse_write_in_read_only(args)
    if args and args[0] == "create":
        raise RuntimeError(f"a create names an id the store mints; call create_record: {args}")
    return _appended(repo_root, args)


def check_close(repo_root: Path, record: str, reason: str) -> None:
    _refuse_write_in_read_only(["close", record, "--reason", reason])
    owned_write.check_close(repo_root, record, reason)


def create_record(repo_root: Path, args: list[str]) -> str:

    _refuse_write_in_read_only(args)
    return owned_write.create(repo_root, args)


def try_write(repo_root: Path, args: list[str]) -> bool:

    _refuse_write_in_read_only(args)
    try:
        _appended(repo_root, args)
    except TrackerDivergenceError:
        return False
    return True


def _owned_comment_rows(repo_root: Path) -> dict[str, list[dict]]:

    kit_module = kit(repo_root)
    return comment_rows.from_ledger(kit_module, kit_module.read_ledger(present_ledger(repo_root)))


def add_comment(repo_root: Path, issue_id: str, body: str) -> None:

    write(repo_root, _comments_add_argv(issue_id, body))


def try_add_comment(repo_root: Path, issue_id: str, body: str) -> bool:
    return try_write(repo_root, _comments_add_argv(issue_id, body))


def read_comments(repo_root: Path, issue_id: str) -> list[dict]:

    try:
        if tracker_absent(repo_root):
            return []
        return _owned_comment_rows(repo_root).get(issue_id, [])
    except READ_FAILURES as exc:
        raise read_refused(exc) from exc


def try_read_comments(repo_root: Path, issue_id: str) -> list[dict]:

    try:
        return _owned_comment_rows(repo_root).get(issue_id, [])
    except TrackerDivergenceError, OSError, ValueError:
        return []


def all_comment_texts(repo_root: Path) -> dict[str, list[str]]:

    try:
        if tracker_absent(repo_root):
            return {}
        rows = all_comment_rows(repo_root)
    except READ_FAILURES as exc:
        raise read_refused(exc) from exc
    return {record: [str(row[COMMENT_TEXT_KEY]) for row in found] for record, found in rows.items()}


def all_comment_rows(repo_root: Path) -> dict[str, list[dict]]:

    return _owned_comment_rows(repo_root)


ARTIFACT_KIND_KEY = "artifact"
ARTIFACT_BODY_KEY = "body"


def add_artifact(repo_root: Path, issue_id: str, kind: str, body: object) -> None:

    _refuse_in_read_only(f"recording {issue_id}'s {kind} artifact writes")
    kit_module = kit(repo_root)
    events = kit_module.events
    draft = events.Draft(
        issue_id,
        events.KIND_ARTIFACT,
        {
            owned_store.packaged_kit("ledger_keys").PROVENANCE_KEY: owned_write.OWNED_PROVENANCE,
            ARTIFACT_KIND_KEY: kind,
            ARTIFACT_BODY_KEY: body,
        },
    )
    try:
        owned_write.land_drafts(repo_root, [draft], f"the {kind} artifact for {issue_id}")
    except (events.LedgerError, OSError, ValueError) as exc:
        raise TrackerDivergenceError(
            f"the {kind} artifact for {issue_id} did not reach the owned ledger: {exc}"
        ) from exc


def read_artifacts(repo_root: Path, issue_id: str) -> dict[str, object]:

    kit_module = kit(repo_root)
    ledger_fold = kit_module.events.fold(kit_module.read_ledger(present_ledger(repo_root)))
    state = ledger_fold.records.get(issue_id)
    if state is None or state.tombstoned:
        return {}
    return dict(state.artifacts)


DISPATCH_SPEND_KEY = "spend_micros"


def add_dispatch(repo_root: Path, issue_id: str, reading: Mapping[str, object]) -> None:

    _refuse_in_read_only(f"recording {issue_id}'s dispatch spend writes")
    kit_module = kit(repo_root)
    events = kit_module.events
    draft = events.Draft(
        issue_id,
        events.KIND_DISPATCH,
        {
            owned_store.packaged_kit("ledger_keys").PROVENANCE_KEY: owned_write.OWNED_PROVENANCE,
            **reading,
        },
    )
    try:
        owned_write.land_drafts(repo_root, [draft], f"the dispatch spend for {issue_id}")
    except (events.LedgerError, OSError, ValueError) as exc:
        raise TrackerDivergenceError(
            f"the dispatch spend for {issue_id} did not reach the owned ledger: {exc}"
        ) from exc


_PUBLISH_DEADLINE_S = 5.0
_PUBLISH_FIRST_WAIT_S = 0.005
_PUBLISH_MAX_WAIT_S = 0.1
_READ_DEADLINE_S = 1.0


def _publish(tmp: Path, export: Path) -> bool:

    deadline = time.monotonic() + _PUBLISH_DEADLINE_S
    delay = _PUBLISH_FIRST_WAIT_S
    while True:
        try:
            tmp.replace(export)
        except OSError:
            if time.monotonic() >= deadline:
                tmp.unlink(missing_ok=True)
                return False
            time.sleep(delay)
            delay = min(delay * 2, _PUBLISH_MAX_WAIT_S)
        else:
            return True


def _dump_record(record: dict[str, object]) -> str:

    return json.dumps(record, separators=(",", ":"), ensure_ascii=False)


def dependency_edge(dep: object) -> tuple[str, str] | None:

    if not isinstance(dep, dict):
        return None
    dep_id = dep.get("depends_on_id") or dep.get("id")
    dep_type = dep.get("dependency_type") or dep.get("type")
    if not isinstance(dep_id, str) or not dep_id:
        return None
    return dep_id, dep_type if isinstance(dep_type, str) else ""


def read_snapshot(repo_root: Path, issue_id: str) -> dict | None:
    queries = owned_store.packaged_kit("queries")
    return queries.read_record(owned_store.present_ledger(repo_root), issue_id)


def read_record(repo_root: Path, issue_id: str) -> dict | None:

    return owned_record(repo_root, issue_id)


def require_record(repo_root: Path, issue_id: str) -> dict:

    record = read_record(repo_root, issue_id)
    if record is None:
        raise RuntimeError(f"the tracker holds no usable record for {issue_id}")
    return record


def holder_name(repo_root: Path) -> str:
    return str(kit(repo_root, HOLDERS_KIT_MODULE).chosen_holder(repo_root, os.environ))


def no_holder_refusal(repo_root: Path) -> str:
    return str(kit(repo_root, HOLDERS_KIT_MODULE).NO_PSEUDONYM)


def held_by_another(repo_root: Path, record: Mapping[str, object]) -> str:

    holder = str(record.get(HOLDER_FIELD) or "")
    return holder if holder and holder != holder_name(repo_root) else ""


def owned_ranking(repo_root: Path, limit: int | None = None) -> dict:

    scheduler = kit(repo_root, SCHEDULER_KIT_MODULE)
    ledger = present_ledger(repo_root)
    answer = scheduler.ranking(ledger)
    events = kit(repo_root, "events")
    states = events.fold(events.read_events(ledger)[0]).records
    free = [
        entry
        for entry in answer.records
        if entry.record not in states or not held_by_another(repo_root, states[entry.record].fields)
    ]
    free = free if limit is None else free[:limit]
    return {
        "schema": answer.schema,
        "fallback_policy": {"sort": answer.sort},
        "recommendations": [
            {
                "rank": entry.rank,
                "fallback_rank": entry.rank,
                "score": entry.score,
                "issue": {"id": entry.record, "title": entry.title},
            }
            for entry in free
        ],
    }


def read_ranking(repo_root: Path, limit: int | None = None) -> dict:

    return owned_ranking(repo_root, limit)


def _redact_paths(value: object) -> object:

    if isinstance(value, str):
        return redact.redact_committed(value)
    if isinstance(value, dict):
        return {key: _redact_paths(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_paths(item) for item in value]
    return value


def _holder_key(event: Mapping[str, Any], kinds: Any) -> str | None:
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return None
    if event.get("kind") == kinds.KIND_FIELD and payload.get("name") == HOLDER_FIELD:
        key = "value"
    elif event.get("kind") == kinds.KIND_CREATED and HOLDER_FIELD in payload:
        key = HOLDER_FIELD
    else:
        return None
    return key if isinstance(payload.get(key), str) else None


def _redact_holder_payload(payload: dict[str, object], holder: str) -> dict[str, object]:
    value = redact.redact_machine_paths(
        redact.redact_secrets(redact.redact_environment(str(payload[holder])))
    )
    return {key: value if key == holder else _redact_paths(item) for key, item in payload.items()}


def _redact_name_outside_holder(value: object, name: str) -> object:

    if isinstance(value, str):
        return redact.redact_name(value, name)
    if isinstance(value, list):
        return [_redact_name_outside_holder(item, name) for item in value]
    if not isinstance(value, dict):
        return value
    holder_event = value.get("name") == HOLDER_FIELD
    return {
        key: item
        if key == HOLDER_FIELD or (holder_event and key == "value")
        else _redact_name_outside_holder(item, name)
        for key, item in value.items()
    }


def git_display_name(repo_root: Path) -> str:
    found = checkout.git(["config", "user.name"], cwd=repo_root, check=False)
    return found.stdout.strip() if found.returncode == 0 else ""


def _validated_scrub_events(contents: Mapping[Path, str], events: Any) -> dict[str, dict]:
    originals: dict[str, dict] = {}
    identities: dict[str, str] = {}
    paths: dict[str, Path] = {}
    for path, raw in contents.items():
        for line in events.ledger_files.lines(raw):
            if not line.strip():
                continue
            parsed = events.from_json(line)
            identity = events.to_json(parsed)
            event = json.loads(line)
            previous = originals.setdefault(event["id"], event)
            paths[event["id"]] = path
            if event != previous or identities.setdefault(parsed.id, identity) != identity:
                raise TrackerDivergenceError(
                    f"{path.name}: {event['id']} has different stored content; "
                    "repair the conflicting copies before scrubbing"
                )
    stored = [events.from_json(_dump_record(event)) for event in originals.values()]
    bounds = events.generation_bounds(stored)
    for event in stored:
        if events.generation_of(event, bounds[event.record]) is None:
            raise TrackerDivergenceError(
                f"{paths[event.id].name}: {event.id} does not re-mint from its own content, so"
                " the generation cannot be derived and nothing is rewritten"
            )
    return originals


def scrub_ledger(
    repo_root: Path,
    *,
    lock_timeout_s: float | None = None,
    display_name: str = "",
) -> int:

    files = sorted(found for glob in LEDGER_GLOBS for found in ledger_dir(repo_root).glob(glob))
    if not files:
        return 0
    events = kit(repo_root).events
    timeout_s = events.DEFAULT_LOCK_TIMEOUT_S if lock_timeout_s is None else lock_timeout_s
    changed = 0
    with events.LedgerLock(ledger_dir(repo_root), timeout_s=timeout_s):
        contents = {path: path.read_text(encoding="utf-8") for path in files}
        originals = _validated_scrub_events(contents, events)
        stored = [events.from_json(_dump_record(event)) for event in originals.values()]
        taken = events.reserved_ids(stored)
        scrubbed: dict[str, dict] = {}
        for event in sorted(
            originals.values(), key=lambda item: item["kind"] == events.KIND_WITHDRAWN
        ):
            clean = dict(event)
            clean["actor"] = redact.redact_name(
                redact.redact_committed(str(event.get("actor") or "")), display_name
            )
            holder = _holder_key(event, events)
            redacted = (
                _redact_holder_payload(event["payload"], holder)
                if holder is not None
                else _redact_paths(event["payload"])
            )
            clean["payload"] = _redact_name_outside_holder(redacted, display_name)
            payload = clean["payload"]
            if event["kind"] == events.KIND_WITHDRAWN and isinstance(payload, dict):
                target = payload.get(events.WITHDRAWN_TARGET)
                if isinstance(target, str) and target in scrubbed:
                    payload[events.WITHDRAWN_TARGET] = scrubbed[target]["id"]
            if clean["payload"] != event["payload"]:
                generation = events.available_generation(
                    clean["record"], clean["kind"], clean["payload"], taken
                )
                clean["id"] = events.event_id_for(
                    clean["record"], clean["kind"], clean["payload"], generation=generation
                )
                taken.add(clean["id"])
            scrubbed[event["id"]] = clean
        planned: list[tuple[Path, str]] = []
        for path, raw in contents.items():
            lines: list[str] = []
            for line in events.ledger_files.lines(raw):
                event = json.loads(line) if line.strip() else None
                if event is None or scrubbed[event["id"]] == event:
                    lines.append(line)
                    continue
                lines.append(events.ledger_files.one_line(_dump_record(scrubbed[event["id"]])))
                changed += 1
            text = "\n".join(lines) + ("\n" if raw.endswith("\n") else "")
            if text != raw:
                planned.append((path, text))
        for path, text in planned:
            tmp = path.with_suffix(f".{os.getpid()}.jsonl.tmp")
            tmp.write_text(text, encoding="utf-8")
            _publish(tmp, path)
    return changed


def all_views(repo_root: Path) -> dict[str, Any]:

    kit_module = owned_store.packaged_kit()
    views = kit_module.views_from_events(
        kit_module.read_ledger(owned_store.present_ledger(repo_root))
    )
    return {record: view for record, view in views.items() if not view.tombstoned}


READ_FAILURES = (TrackerDivergenceError, OSError, ValueError)


def tracker_absent(repo_root: Path) -> bool:
    return not ledger_dir(repo_root).is_dir() and owned_store.vault_context(repo_root) is None


def read_refused(exc: BaseException) -> TrackerReadError:
    return TrackerReadError(
        f"the tracker records could not be read: {exc}; run "
        "`python3 .basicly/core/kit/tracker/cli.py fsck --vault URL` in a vault consumer, or "
        f"`python3 .basicly/core/kit/tracker/cli.py fsck {owned_store.LEDGER_DIR.as_posix()}` "
        "for a local ledger, to name the broken line"
    )


def all_records(repo_root: Path) -> list[dict]:

    try:
        if tracker_absent(repo_root):
            return []
        kit_module = kit(repo_root)
        found = kit_module.read_ledger(present_ledger(repo_root))
        ledger_fold = kit_module.events.fold(found)
        views = kit_module.views_from_events(found)
    except READ_FAILURES as exc:
        raise read_refused(exc) from exc
    reserved = _reserved_keys()
    return [
        _rendered(issue_id, ledger_fold.records[issue_id], views, ledger_fold.records, reserved)
        for issue_id in sorted(ledger_fold.records)
        if not ledger_fold.records[issue_id].tombstoned
    ]


def vault_holders(repo_root: Path) -> Mapping[str, Any] | None:
    vault_cli = owned_store.packaged_kit("vault_cli")
    reached = vault_cli.presented(ledger_dir(repo_root), time.time, all_projects=False, asked="")
    if reached is None:
        return None
    return vault_cli.vault_fold.fold(vault_cli.vault_clone.valid_events(reached[1])).records


def ledger_shown(repo_root: Path) -> str:
    ledger = ledger_dir(repo_root)
    return (
        ledger.relative_to(repo_root) if ledger.is_relative_to(repo_root) else ledger
    ).as_posix()


def export_comment_texts(record: Mapping[str, object]) -> list[str]:
    comments = record.get("comments")
    if not isinstance(comments, list):
        return []
    return [
        str(comment["text"])
        for comment in comments
        if isinstance(comment, Mapping) and isinstance(comment.get("text"), str)
    ]
