# Live board

Design for basicly-0xau7su, 2026-12-13. Design only; the Orchestrator decides the open decisions before any build.

The live board extends the kit board that the principal already watches (`basicly tracker serve`). It adds no second board. It adds a view across projects, a goal and tree view, and session and CI state per record. Method: one architect draft, one researcher report on other trackers, and three review lenses (claim check, simplicity and reuse, real time and connector risk). The lenses corrected the draft; this note holds the corrected design.

## Goal

The principal sees at any time what the factory does, from the goal down to one record, without asking a session (principal, 2026-12-13T10:56:44Z). The board connects to the data, prepares and cleans it, and shows it in real time at 4 zoom levels:

| Level | Shows |
| --- | --- |
| 0 | goal and bet status |
| 1 | products, each with its anchor epic |
| 2 | tree with dependency edges: done grey, active bright, future outlined |
| 3 | one record with history, session, commits and CI |

Done: the principal answers from the board alone what runs now, what waits, and how today's work ties to the goal. A data-age check fails when the shown data is older than its limit.

## What exists today

| Surface | Entry point | Consumer | State |
| --- | --- | --- | --- |
| Kit board server and `/api/v1` | `.basicly/core/kit/board/server.py` `run`, from `basicly tracker serve` | the principal's browser | live; one server reads one prefix |
| Kit board page | `.basicly/core/kit/board/web/index.html` (1344 lines) | the same browser | live; polls `/api/v1/version` every 2 s, reloads open records every 15 s |
| Record map | `.basicly/core/kit/tracker/record_graph.py` `plan`, drawn by `index.html` | the page | live; dependency waves of an epic's direct children |
| Static HTML board | `.basicly/core/kit/tracker/board.py` (`cli.py board DIR --out FILE`) | none outside its tests | superseded; its page says nothing updates on its own |
| Board JSON | `src/basicly/tracker_board_json.py`, from `basicly tracker list --json --all-projects` | steerly `goal.py`, `needs.py` | live; all prefixes of one vault, with `ready` |
| Adapter contract v1 | `basicly tracker items --json`, `describe --json` | handily `readers/basicly.ts` (items only); handily `adapter.ts` for user adapters | live; must stay |
| Activity board note | `docs/design/harness-activity-board.md` | none | dead; its code was removed in 861c5420c |

Measured on the live server (port 8766, GET only, 2026-12-13):

- A local comment write moved `/api/v1/version` and the record showed the comment within about 2 s after the write ended.
- `/api/v1/records/handily-fwkt` answers 404: the server sees only the `basicly` prefix.
- The 15 s refresh reads the four open status lists (about 160 KB) plus `/ready`, `/blocked` and `/refine`. Closed records load once and on demand.
- `/ready` took 7.6, 6.6 and 1.3 s cold, then 0.05 s warm. The cold cost is the ready ranking, which runs the readiness check once per project over all events (about 4 s on the backlog vault, measured in process by the architect).

Read paths that matter:

- A GET never fetches the vault. `read_ledger` passes `wait=False`, and a held clone is not fetched. A remote write appears only after some local write or hook fetches.
- A board POST does fetch, through the write admission path.
- Three row shapes disagree: `items` gives a null priority, Board JSON defaults priority to 2, kit `list` rows have no `id` key.

## Data flow, vault to page

**Connect.** The serve process fetches each configured vault on a timer of `FRESH_S` (30 s) with `vault_view.sync`, which only fetches. A read never fetches: every host read passes `wait=False` by name and never waits on the fetch lock. A read takes the view lock with no wait and serves the last good model with its age. Sessions come from the session files that the orch kit keeps (`orch_state/store.sessions`). CI comes from `gh run list` per repository every 60 s, only while a page is open.

**Prepare.** Reuse, do not refold:

- levels 0 and 1: Board JSON `report` per vault, without its `_ready` call;
- level 2: the record map, extended to recurse into children that have children, with edges from each row's `inside` list;
- level 3: the existing `/api/v1/records/<id>`, plus a `live` key added by an engine-side provider: session, commits (`git log --grep "(<id>)"`, fields sha, subject and date only) and CI runs by head SHA.

**Clean.** A field allowlist plus `redact_committed` on free text. No `cwd`, `host`, `transcript`, path or author email leaves the server. Sessions show by name and project. A test pins the allowlist.

**Show.** Keep the 2 s poll of `/api/v1/version`. The token becomes a sha256 over the ledger stamps, the vault fetch time, the session-file stamps and the CI check time, so a CI or session change also moves it. Python `hash()` is salted per process and cannot serve as the token.

**Latency, stated as the time from the vault push to the page:**

| Change | Limit |
| --- | --- |
| local write | 5 s, as p95 over 10 timed writes |
| remote write, from its vault push | 35 s |
| CI result | 65 s |

A remote write reaches the vault push when its clone shares: at once with `sync --urgent`, else at the bulk share slot, up to 180 s later. The board cannot shorten that wait; the share path owns it.

## The four levels

| Level | Data | Source | Read model |
| --- | --- | --- | --- |
| 0 | goal title and text; bet status | goal record dev-texcu5; one named benchmark record | `{goal:{id,title,text}, bet:{record,status,resolution}}` |
| 1 | anchor epic, counts by status, sessions working, last main CI | anchors (D4), Board JSON, sessions, gh | `products:[{name,prefixes,anchor,counts,working,ci}]` |
| 2 | anchor subtree with parent-child and blocks edges | record map | map rows with `inside` edges, folded by subtree |
| 3 | record, history, comments, holder, session, commits, CI | `/records/<id>` plus `live` | show JSON plus `live:{session,state,age,commits,ci}` |

Level 2 is large: basicly-gtb19bg has 150 descendants and 124 blocks edges. The page folds by subtree; it does not cut at a fixed node count.

## Connector interface

A connector is a program with an argv contract that extends adapter contract v1 additively. `contract` stays 1, because handily refuses any other value. handily ignores unknown keys in `describe` and builds items only from the fields it names.

| Command | Required | Returns |
| --- | --- | --- |
| `describe --json` | yes, exists | adds `capabilities` |
| `items --json` | yes, exists | adds optional `project`, `holder`; `parent` is already read |
| `items --json --all` | optional, capability `closed` | closed items too, for level 2; handily never sends it |
| `changes --json` | optional | `{token}` from file stamps; without it the host polls `items` every 60 s |
| `edges --json` | optional | `[{from,to,type}]`; without it level 2 shows parents only |
| `history --json ID` | optional | `[{at,kind,actor,summary}]`; without it level 3 shows the item only |

Connectors never report sessions or CI; the host joins those. Only `project` and `holder` on `items` are built now. The optional commands are built with the first real foreign tracker.

Other trackers (sources checked 2026-12-13 by the researcher):

| Tracker | Read | Change signal | Fit |
| --- | --- | --- | --- |
| beads (gastownhall/beads, Dolt store) | `bd export` or `bd list --json --all -n 0` | `bd events tail` (opt-in), `--updated-after` | needs a small contract-v1 wrapper |
| beads_rust (`br`) | `br list --json --all` | auto-flushed `.beads/issues.jsonl` | licence rider bars Anthropic agents from running it; decision D10 |
| beans (hmans/beans) | `beans list --json` | watch `.beans/` | no holder, no comments, no history; level 3 shows the item only |
| Jira Cloud | `/rest/api/3/search/jql`, paged | webhooks need admin or app and expire; poll `updated >=` | token from the environment; per-connector latency limit |

handily today reads beads and beans as files, not through the argv contract. A beads or beans connector is new code.

## Sessions and CI

| Source | Proves | Does not prove |
| --- | --- | --- |
| orch session files | working, needs-you or idle at their update time; a dead session by pid | sessions on other machines |
| vault claims | who claimed what, from any machine | that anything runs |
| `gh run list`, `gh pr checks` | GitHub CI state | anything when gh is missing; the board shows "CI unknown" |

The board never derives "running" from `in_progress`. A remote session shows as a claim with runtime "unknown".

## Data-age check

The check fails when a vault's fetch age (`fetched_age`) or the CI check age is above 2 x `FRESH_S` while a page is open, or when an `in_progress` record has a joined local session that is working and the record's newest event is older than 2 hours. Every factory response carries `fetched_at`. The demonstration uses three fixtures: stale (exit 1), fresh (exit 0) and network down (exit 1, with the last good model shown and its age).

## What to delete

| Code | When | Also update |
| --- | --- | --- |
| `docs/design/harness-activity-board.md` | now (this change) | the link in `docs/architecture/conventions.md` |
| `.basicly/core/kit/tracker/board.py` and `tests/test_kit_tracker_board.py` (751 lines) | after level 2 ships | `ledger_views.py` import, `vault_cli.py` `READS`, `GUIDANCE.md`, `REFERENCE.md`, `SPEC.md`, `docs/reference/kits.md`, a changelog fragment |

Board JSON stays: it is the read model for levels 0 and 1, and steerly reads its `ready` field.

## Open decisions

1. **D1, where the cross-project view runs.** (a) Add `serve --all-projects` to the kit, threaded into `read_ledger`, plus an engine-side provider passed into `run` for the dev goal, sessions and CI. (b) A new engine server. (c) Kit only, with no sessions and no CI. **Recommend (a).** It fails if the provider must import engine code into the kit; the provider stays in the engine and passes a callable. Port 8765 gets nothing until the workspace leaves 0.74.0.
2. **D2, connector form.** (a) argv contract v1, additive. (b) Python protocol. **Recommend (a):** the foreign CLIs are not Python and handily already reads contract v1 for user adapters. It fails on process start cost (0.3 to 1 s per poll); `changes` keeps that to one cheap call.
3. **D3, push or poll.** (a) Keep the 2 s version poll. (b) Server-sent events. **Recommend (a),** already built. It fails if the token read ever waits on a fetch; reads never wait.
4. **D4, product anchors.** (a) Rewrite the goal record's repository goals as `- REPO: GOAL (anchor: ID)` lines and gate them with `align.py`. (b) Parse the prose. **Recommend (a).** It fails if a later edit turns the list back into prose; the gate catches that.
5. **D5, bet status.** (a) Status and resolution of one named benchmark record. (b) A line in the goal record. **Recommend (a).** It fails because `completed` cannot say supported or refuted; the record needs a resolution value for that.
6. **D6, session truth.** (a) orch session files through `orch_state/store.sessions`, then vault claims. (b) steerly `needs`. **Recommend (a);** (b) would turn the dependency around, since steerly calls basicly. It fails for sessions on other machines, which show as claims.
7. **D7, ranking.** (a) Rank on every change (about 4 s). (b) Show blocked from edges and load ready lazily, now. (c) Fix the per-project loop in the ranking. **Recommend (b) now and (c) as a tracker bug.** It fails if steerly needs `ready` fresh on every poll; it still gets it from Board JSON.
8. **D8, privacy.** (a) A field allowlist plus `redact_committed`. (b) Redaction only. **Recommend (a),** with a test that pins the allowlist. It fails when someone adds a field without review; the pin test refuses it.
9. **D9, age threshold.** (a) Board constants: 2 x `FRESH_S` for data, 2 hours for a working record. (b) Import orch's `STALE_AFTER`. **Recommend (a):** `STALE_AFTER` means a session file is not updated, a different fact.
10. **D10, beads_rust.** (a) No `br` connector; read its `.beads/issues.jsonl` file as data. (b) No support. (c) Ask for legal advice. **Recommend (a) only after the principal decides,** because its licence rider withholds rights from Anthropic and counts running it in automated pipelines as use.

## Build order

Each slice is one record and one pull request.

1. **Fast ready.** D7(b) on the existing page, and a tracker bug for the per-project ranking loop. Demo: `curl -s -o /dev/null -w '%{time_total}' 127.0.0.1:8766/api/v1/ready` under 0.5 s cold.
2. **Serve fetches on a timer, reads never wait.** Demo: after `sync --urgent` on a second clone, `/api/v1/version` changes within 35 s; with the network down, reads still answer and carry `fetched_at`.
3. **`serve --all-projects`.** Demo: `curl -s 127.0.0.1:8766/api/v1/records/handily-fwkt` answers 200.
4. **Provider with levels 0 to 2 and the factory route.** Needs D1 and D4. Demo: `curl -s 127.0.0.1:8766/api/v1/factory | jq '.products|length'` prints the product count.
5. **Session and CI `live` key, token and data-age check.** Demo: the three fixtures exit 1, 0 and 1.
6. **Deletions.** Demo: `rg -n "tracker_board\b|board.write" .basicly/core src` finds nothing, with a positive control on a kept name.
