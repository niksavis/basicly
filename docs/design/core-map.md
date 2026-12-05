# core-map.md: sizes and where every section of today's files goes

Status: proposal, 2026-12-05. Read-only design; nothing in any repository was changed.

## 1. Size, measured

| File | Bytes | Lines | Command |
| --- | --- | --- | --- |
| Shared core alone (`core/AGENTS.core.md`) | 3,249 | - | `wc -c core/*` in this folder |
| Core + basicly block (`core/AGENTS.basicly.md`) | 4,031 | 63 | `wc -c -l core/AGENTS.basicly.md` (683 words, `wc -w`) |
| Core + development block (`core/AGENTS.development.md`) | 4,236 | 57 | `wc -c -l core/AGENTS.development.md` |
| Today: root `AGENTS.md` = `.claude/CLAUDE.md` = `copilot-instructions.md` | 18,784 each | 216 | `wc -c` (measured) |
| Today: basicly, the same three files | 10,660 each | - | `wc -c` (measured) |
| Today: handily `AGENTS.md` / `CLAUDE.md` | 17,390 / 15,799 | - | `wc -c` (measured) |
| Today: terminal `AGENTS.md` / `CLAUDE.md` / copilot | 11,319 / 11,680 / 11,204 | - | `wc -c` (measured) |

Budget rule for the projection gate: shared core at most 4,096 bytes, project block at most 2,048 bytes, projected file at most 6,144 bytes. All three are met by the drafts above (measured).

**Double loading in a housed project.** This session (working directory `basicly/`) received both `development/.claude/CLAUDE.md` and `basicly/.claude/CLAUDE.md` (observed in the session context), so Claude walks up past the project's own git root. With the light files, the worst case is 4,236 + 4,031 = 8,267 bytes, of which 3,249 are the same core twice; today it is 18,784 + 10,660 = 29,444 bytes (measured sums). Two ways to remove the duplicate, both unverified: (a) Claude's `claudeMdExcludes` setting excludes the parent folder's `.claude/CLAUDE.md` from housed projects (verified by E0-S1: it takes glob patterns matched against absolute paths, see `docs/interfaces/agent-hooks.md` Q3); (b) the development root file carries only the development block and imports the core with `@` only when the working directory is the root (not possible with static files; rejected). Recommended: accept 8.3 KB for now, check (a) in story E1-S3.

Codex: the research file says root + handily AGENTS.md (36,174 bytes) overflows Codex's 32 KiB limit. That assumes Codex reads the development root file from inside handily. Codex stops at the project root, which by default is the nearest folder with `.git` (my reading of the Codex docs from memory, not re-checked today; confidence medium). handily has its own `.git`, so the overflow may not happen. Either way the light files remove the risk. Proof: `codex exec "print the paths of the AGENTS.md files you loaded"` inside `handily/`.

## 2. The proposed core

The exact text is `core.md` in this folder (shared core plus the two project blocks), and the projected files are `core/AGENTS.basicly.md` and `core/AGENTS.development.md`. It has five parts: Never, Ask first, Done, Work, Checks that run. The last part describes the environment instead of prescribing a procedure (the FreeHand direction: boundaries by checks, not prose).

What it keeps and why a gate cannot hold it:

- **Never** (secrets, injection, error leakage, gate bypass): the scans hold part of the secret rule at commit time, but injection, leakage in error messages and "do not weaken a gate" are judgement on code a check cannot read in full.
- **Ask first**: approval is a human fact; no hook can know whether the person said yes. The discard and force-push parts are also hooked, but only for Claude today (`hooks.yaml`: `discard-guard` has `manager: claude`), so the prose stays until E3 brings the guard to Codex and Copilot.
- **Done**: the definition of done is a goal, not a check.
- **Work**: record-per-branch, commit-message shape (also gated), local test scope (also gated by `local-test-guard`), absence-claim control, decide-or-ask, plain writing.
- **Checks that run**: one-line descriptions, so the agent does not waste a turn learning a boundary by refusal.

## 3. Every section of today's files, and where it goes

Today's root file has 27 headings (`awk '/^#/{print NR": "$0}' .claude/CLAUDE.md`, measured): four level-2 headings (Never do, Ask first, Commands, Always do) and 23 level-3 sections, so 24 units with content, numbered below with Commands as #4. basicly's file (same command) has 21 level-3 sections plus Commands: five of them are not in the root file (Release Fragments, External Review, Ownership, Model Tier Routing, Rendered Surfaces), and its Commands and Project Overview differ in content. Legend: **kept** (in the core or a project block), **deleted**, **moved to skill NAME**, **replaced by gate NAME** (with where that gate runs).

### Root `development` file (18,784 bytes)

| # | Section (line) | Decision | Note |
| --- | --- | --- | --- |
| 1 | Code Is Authoritative (4) | **kept**, shortened (Never, 4th bullet) | The observer-repair paragraph is **deleted**: it describes the harness controller. A person can still grant a bypass; the core says "say so and stop". The no-comments bullet is **replaced by gate `no-comments`** (git pre-commit, agent-independent) and described in "Checks that run". |
| 2 | Secure Coding (11) | **kept**, shortened | The machine-path bullet is also held by `internal-info-scan` and `tracker-path-scan` (git), but only for configured strings, so the prose stays. The holder-field exception is **deleted** from the core: the holder name lives in the backlog vault, not in the repository, so the rule does not reach it; the vault stays (owner correction 2026-12-05T15:04Z). |
| 3 | Require Explicit Confirmation (21) | **kept** | "Undo your edit from a prior copy" **deleted** (unclear). "A new phase or agent needs no repeat approval" **deleted**. Added: agent settings and hook configuration, merge to main, tag, release (today these sit in the orchestration rules). |
| 4 | Commands (34) | **kept** in the project blocks (basicly: five commands; development: one line naming `basicly tracker ready`, `build`, `check`) | `basicly session start` **deleted** (session-start hook prints the same; see hooks.md). The `cli.py create/claim/close` lines become `basicly tracker ...` after E4. |
| 5 | Orchestrated Session (62, 37 lines) | **moved** out of basicly to the orchestrator's own files (`.basicly-local/orchestrator/rules.md`) | Out of goal for basicly. The development block keeps one pointer line. Fails safe: a session that never reads the rule asks instead of acting. |
| 6 | Relayed Owner Approval (99) | **moved** with #5 | Same pointer line. |
| 7 | Subsidiarity and Enforcement Locality (103) | **kept** in the development block | One bullet. |
| 8 | Workspace Guardrails (109) | **kept** in the development block, shortened | "Use relative paths only" **deleted** (contradicted by the agent notes that ask for absolute paths). |
| 9 | Orchestrator Files (116) | **moved** with #5 | The privacy part is kept (development block, 3rd bullet). |
| 10 | Project Overview (122) | **kept** in the development block | `.scripts/projects` line **deleted** (discoverable). |
| 11 | Agentic Kanban (130, 11 rules) | **deleted** from always-on | "Done means delivered" is kept in Done. WIP limits, oldest-first, flow metrics belong to the orchestrator if it still wants them (out of basicly's goal: "anything that makes the agent follow long procedures"). |
| 12 | Writing Style (146) | **kept** (last Work bullet) | |
| 13 | Coordination and Tracking (152) | **kept** in the development block, shortened | Orchestrator bullets **moved** with #5. |
| 14 | Shell Quirks (159) | zsh bullet **replaced by gate `bare-var-guard`** (tool-call guard; Claude today, all three after E3); `rg` bullet **kept** in the development block | No check can know that `rg` skips ignored housed projects. |
| 15 | Knowledge Priming (164) | **deleted** | Restates vendor precedence. |
| 16 | Harness Loop (168) | **deleted** | `tracker-bootstrap.py` becomes part of `basicly install` (E7); harness-loop is out of goal. |
| 17 | Decision Protocol (176) | **kept**, one bullet | "Two failed approaches" **deleted**. |
| 18 | External Facts (182) | absence-claim control **kept**; the rest **moved to skills `interface-facts` and `falsify-first`** (already there; E1-S2 checks) | Their descriptions are in the skill listing, which loads on demand. |
| 19 | Core Rules (188) | "search the callers" **kept**; test bullet **moved to skill `test-discipline`** | |
| 20 | Mistake Proofing (193) | **moved to skill `repair-in-place`** (carried by story E1-S2) | The usage-error rule stays in Never. |
| 21 | Non-Interactive Shell (199) | **deleted**; scripted-replacement count **moved to skill `cli-tools`** | Agents already run non-interactively. |
| 22 | Quality Gate (204) | **kept** (local test scope, report what ran) and **replaced by gate `local-test-guard`** (tool-call guard, all three agents today) | The harness-loop reference **deleted**. |
| 23 | Git Discipline (210) | **kept** | |
| 24 | Session Completion (214) | **deleted** | `session-finish` is out of goal. Cleanup after merge is in Done. |

### basicly-only sections (10,660 bytes)

| Section | Decision | Note |
| --- | --- | --- |
| Commands (setup, test, verify, catalog checks) | **kept** in the basicly block, shortened | `lefthook_artifacts.py --download` and `hooks-build` become part of `basicly install` (E2/E7). The six separate `*-check` commands collapse into `basicly check` (E1-S1). |
| Project Overview | **kept** in the basicly block | |
| Release Fragments | **kept**, one bullet; held by CI checks `release-notes` and `check_release_fragments.py` | |
| External Review | **moved to skill `falsify-first`** (it already has a third-party reference) | |
| Ownership | **deleted** | Generic. |
| Model Tier Routing | **deleted** | Claude-only (`tier-injection`, `manager: claude`); out of goal. |
| Rendered Surfaces | **moved to skill `validate-as-consumer`** | |
| Agentic Kanban, Harness Loop, Knowledge Priming, Session Completion and the shared sections | as in the root table | |

### Claude-only extras outside the instruction files

| Item | Decision |
| --- | --- |
| Output style `tired-engineer.md` (2,305 bytes, `wc -c .claude/output-styles/tired-engineer.md`, measured; also set as `outputStyle` in `~/.claude/settings.json`) | **deleted** from basicly. The user-level setting is the owner's choice (owner decision). |
| 15 agent sources in `.basicly/core/agents`, projected as 12 Claude agents and 12 Copilot agents (`ls .claude/agents .github/agents \| wc -l`, measured) | **deleted** except where all three agents can use one (E5-S3). |
| `subagentPromptCacheTtl`, `skillListingBudgetFraction` in project `.claude/settings.json` | kept only if `basicly install` needs them; they are harmless settings, not instructions. |

## 4. What this does not cover

- I did not run an agent against the new core, so adherence and refusal rates are not measured. The FreeHand paper's refusal finding (10 of 10 with Codex's long prompt) is the authors' own number and was not reproduced here.
- I did not read handily's and terminal's project sections line by line; their project blocks are E7 stories.
- The ask-first list is wider than today in one place (agent settings and hook config). That is deliberate: those edits already need the person's approval under the orchestration rules.
