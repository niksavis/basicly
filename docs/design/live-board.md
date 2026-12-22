# Live board

Design for basicly-0xau7su, 2026-12-13. The Orchestrator decided D1 to D9 on 2026-12-13 at 11:50 UTC as recommended; the principal decided D10 at 11:53 UTC (see Decisions).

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
| Board JSON | `src/basicly/tracker_board_json.py`, from `basicly tracker list --json --all-projects` | STEER-IT `src/steer_it/goal.py`, `src/steer_it/needs.py` | live; all prefixes of one vault, with `ready` |
| Adapter contract v1 | `basicly tracker items --json`, `describe --json` | handily `readers/basicly.ts` (items only); handily `adapter.ts` for user adapters | live; must stay |
| Activity board note | `docs/design/harness-activity-board.md` | none | dead; its code was removed in 861c5420c |

Measured on the live server (port 8766, GET only, 2026-12-13):

- A local comment write moved `/api/v1/version` and the record showed the comment within about 2 s after the write ended.
- `/api/v1/records/handily-fwkt` answers 404: the server sees only the `basicly` prefix.
- The 15 s refresh reads the four open status lists (about 160 KB) plus `/ready`, `/blocked` and `/refine`. Closed records load once and on demand.
- After a vault head move (`basicly tracker sync` printed `moved: true`), the first read paid the view rebuild: `/version` 3.5 s, then `/records?status=in_progress` 0.62 s and `/ready` 0.42 s; repeats 0.33 s and 0.05 s. After a local write, `/ready` took 1.0 s once, then 0.05 s. The cold cost of the served board is the view rebuild, paid by whichever read comes first, usually the 2 s version poll. A review lens saw 7.6 and 6.6 s cold on `/ready` once; that was not reproduced.
- `basicly tracker list --json --all-projects` (Board JSON) took 8.6 and 7.6 s with no cache. Its ready step ranked each project over all events, so it refolded everything once per project (slice 1).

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
| beads_rust (`br`) | `br list --json --all` | auto-flushed `.beads/issues.jsonl` | licence rider bars Anthropic agents from running it |
| beans (hmans/beans) | `beans list --json` | watch `.beans/` | no holder, no comments, no history; level 3 shows the item only |
| Jira Cloud | `/rest/api/3/search/jql`, paged | webhooks need admin or app and expire; poll `updated >=` | token from the environment; per-connector latency limit |

handily today reads beads and beans as files, not through the argv contract. A beads or beans connector is new code.

By D10, version 1 builds and tests only the connector for our own tracker. No connector for beads, beads_rust, Jira or beans is built, and the board reads none of their data. The contract stays so that others can plug in later.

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

Board JSON stays: it is the read model for levels 0 and 1, and STEER-IT reads its `ready` field.

## Decisions

| Decision | Outcome |
| --- | --- |
| D1 cross-project view | `serve --all-projects` in the kit plus an engine-side provider for the goal, sessions and CI. The workspace moves to the current release through dev. |
| D2 connector form | argv contract v1, additive |
| D3 push or poll | keep the 2 s version poll; reads never wait on a fetch |
| D4 product anchors | the Orchestrator rewrites the goal record lines as `- REPO: GOAL (anchor: ID)`, gated by `align.py` |
| D5 bet status | status and resolution of benchmark record dev-tuirfi, with the resolution values supported and refuted |
| D6 session truth | orch session files through `orch_state/store.sessions`, then vault claims |
| D7 ranking | blocked from edges; ready is computed once per built view, never on a page read; the per-project ranking loop is fixed in slice 1 |
| D8 privacy | field allowlist plus `redact_committed`, pinned by a test |
| D9 age limits | board constants: 2 x `FRESH_S` for data, 2 hours for a working record |
| D10 other trackers | principal, 2026-12-13 11:53 UTC: no connector except our own tracker for now; nothing for beads_rust, beads, Jira or beans, and no reading of their data |

## Build order

Each slice is one record and one pull request. The order was re-cut on 2026-12-13 after the measurements above: the cold cost is the view rebuild and the uncached all-projects read, not the page.

1. **Rank all projects in one fold.** The all-projects read folds once and ranks each project with its own template. Demo: the old and new reads print the same records and ready flags on one vault head, and the new one is faster (measured 6.1 s to 3.7 s mean, 3 runs each).
2. **Serve fetches and rebuilds on a timer; reads never wait.** A thread in the serve process fetches every 25 s, rebuilds the view when the clone moved and stores the answers of the page reads; a board write rebuilds before it answers. Demo: after `sync --urgent` on a second clone, the served record shows the change within 35 s; with the network down, reads answer from the last built view. Measured on 2026-12-13 with the page load (`/version` every 2 s, the 8 page reads in parallel every 15 s and on each version change, a board write each 60 s), 240 s per run, 4 runs: no read over 1 s (maximum 0.49, 0.46, 0.40 and 0.58 s; the last run on the merged code); before, on the same load, the maximum was 18.5 s. An engine-owned child process was not built: the thread met the target, works without the engine and keeps the engine redaction in the same process. A child process that built the view without stored answers still gave reads up to 2.4 s.
3. **`serve --all-projects`.** Demo: `curl -s 127.0.0.1:8766/api/v1/records/handily-fwkt` answers 200.
4. **Provider with levels 0 to 2 and the factory route.** Needs D1 and D4. Demo: `curl -s 127.0.0.1:8766/api/v1/factory | jq '.products|length'` prints the product count.
5. **Session and CI `live` key, token and data-age check.** Demo: the three fixtures exit 1, 0 and 1.
6. **Deletions.** Demo: `rg -n "tracker_board\b|board.write" .basicly/core src` finds nothing, with a positive control on a kept name.
