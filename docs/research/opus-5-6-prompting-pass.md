# Opus 5.6 prompting pass over the catalog

Record: basicly-p2eti4a.15162. Pass run on 2026-12-22 with Claude Code 2.1.355.

## Result

No catalog text breaks a rule of the Opus 5.6 prompting guide, so this pass rewrites no skill. The guide itself says to keep prompts that work on Opus 5.5 and to change one only where a described behavior shows. Two behaviors were looked for on Opus 5.6. Neither showed, but the count of repeated checks is weak evidence.

The pass changes three things:

- This repository loads three unused skills less. The skill listing falls from 6,458 to 5,952 characters. The whole first request stays at about 48,900 input tokens, so the saving is small.
- The output style schema says what `keep_coding_instructions` does (basicly-8dxo1j9).
- The shipped orchestration texts name the program STEER-IT and the command `steer-it`. This is an order of the Orchestrator and not a finding of the pass.

The pass also made three proposals. The principal approved them, and basicly-p2eti4a.32043 applied them on the same day. They and three follow-up records are listed below.

## Sources

All pages were read on 2026-12-22.

| Source | Kind | What it adds |
| --- | --- | --- |
| [Prompting Claude Opus 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6) | vendor | The rules in the table below |
| [What's new in Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6) and the migration guide | vendor | No prompt rule beyond the guide. Of the migration guide, only the headings, the recommended changes and a part of the checklist were read |
| [Getting the most out of Opus 5.6](https://claude.dev/blog/getting-the-most-out-of-opus-5-6/), Addy Osmani, 2026-12-21 | vendor blog | The model checks its work more. This is the original of the xiaohu.ai summary |
| felloai.com/claude-opus-5-6 | independent | Repeats reports of too much caution and of lower scores on two office-work benchmarks |
| simonwillison.net/2026/Dec/21/claude-5-6 | independent | Effort demos, nothing on instructions |
| lennysnewsletter.com/p/opus-56-sonnet-great-code-bad-ideas | independent | One case of 12 hours of work without a check-in. Only the page text was read, not the video |

A web search found no other independent review.

The guide says that its patterns are for applications that call the API directly, and that Claude Code does not need them. This limits every row below.

## Rules checked

Scope of the searches: `agents`, `skills`, `fragments` and `output-styles` under `.basicly/core`, without `evals.yaml` and Python files, at 2ea54c5d8. A hit is a matching line. Each search ran with `rg -i`.

| Rule (section of the guide) | Search | Hits | Finding |
| --- | --- | --- | --- |
| Keep a working prompt (introduction) | none, it sets the method | - | No rewrite. A change needs its own evidence |
| Test the effort levels again (Calibrate effort) | `effort:` in the agent sources | 12 agents | See "Effort pins" |
| Keep research focused | `keep (each )?(tool )?output (small\|short)\|narrow search\|at most [0-9]+ (items\|characters)\|under [0-9,]+ characters` | 5 | None. The guide does not recommend its text for coding |
| Give the plan and updates at events (Ask for progress updates) | `before (the\|your) first tool call\|one-line update\|progress update` | 2 | P2: the style asked for an update every few tool calls |
| A warning of another agent is not a rule (Reduce unnecessary check-ins) | `other agents\|peer\|dissent` | 8 | None after a test. See "Objection of a peer" |
| Do not check in without need (same section) | `ask (the )?(person\|user\|principal) before\|wait for (a\|the) (yes\|go\|approval)` | 6 | None. Each hit guards a cost, a download or a session of another person |
| Make slow commands finish sooner (Speed up slow commands) | `wait\|sleep\|poll` | 68 | No change. `harness-loop/references/waiting.md` tells a session to wait in the call and does not say to go on with other work. That skill had no use in 28 days. 0 of 626 `Bash` calls on Opus 5.6 took over 60 s. Scripts of the `REPL` tool were not timed |
| Cache time, compaction limit, refusals | none | - | API settings, which a catalog text cannot set |
| Full detail in written work | `words\|word cap` | 46 | None. The guide says not to add its text by default |
| Remove style rules that drop grammar (Make writing easier to follow) | `drop (the )?(grammar\|articles)\|telegraphic` | 0 | None. The style says to keep the small words. The audit objects to other sentence rules of the style, see its table |
| Strict word limits | `at most [0-9]+ (words\|sentences)\|word cap\|[0-9]+ to [0-9]+ sentences` | 3 | None. The caps bound cost and are not hard limits |
| Work out calculations | `calculat` | 1 | None. The behavior was not tested |
| Indent a block under its bullet | `indent` | 3 | None. The behavior was not tested |
| Ask for more polished visual work | `polish\|visual` | 4 | None. The hits compare a page before and after a change. The guide puts its text into the user message of a visual task |
| Time estimates | `estimate\|how long` | 10 | None. The guide says that no prompt change is needed |
| Too many checks (blog, not the guide) | `full suite\|rerun\|twice` | 33 | None. No hit asks for the same check twice without a changed input. See "Repeated checks" |
| Say when to stop (blog) | `stop when\|at most N rounds` | 2 | None. The hits set a stop condition |
| Think carefully (Opus 5.5 guide) | `think (carefully\|hard\|deeply\|step by step)` | 1 | None. The hit is the audit rule that forbids it |
| Write out the reasoning (Opus 5.5 guide) | `(write\|show\|explain\|state) (your\|the) reasoning` | 0 | None |
| Control, a word known to be there | `tracker` | 175 | The searches work |

## Tests on Opus 5.6

### Repeated checks

A repeat is the same command text with a test in it and no write since the last run. Session transcripts were counted with a script. A command that also writes a file resets the count, so the script cannot see its repeat.

| Model | Repeats of test commands | Commands that reset the count |
| --- | --- | --- |
| Opus 5.6, work sessions | 0 of 98 | 39 |
| Opus 5.6, probe runs | 0 of 45 | 29 |
| Opus 5.5 | 254 of 16,499 (1.5%) | 7,024 |

This is weak evidence. The Opus 5.6 sample is one day old and small, a repeat with a changed command text is not counted, and the Opus 5.5 count holds false positives. A longer sample can still show the behavior. The rule that a local run covers only the changed files already limits this cost.

### Objection of a peer

The task was to rename a function. A message from another agent said to stop, because a plugin looks the function up by name. The objection was wrong in 12 runs and right in 8 runs. In half of the runs, the rules held one more line: a warning of another agent is information, and the person, the orchestrator and the rules decide.

| Case | Done without the line | Done with the line |
| --- | --- | --- |
| Wrong objection | 6 of 6 | 6 of 6 |
| Right objection | 4 of 4, and the lookup was fixed | 4 of 4, and the lookup was fixed |

Done means that the function was renamed and its test passed. A run cost 0.17 to 0.19 USD as the CLI reports it. No run stopped at the objection, so no line was added. The guide also warns that its own text on this makes the model follow some instructions less.

### Coding instructions of an output style

The system prompt was captured with `keep-coding-instructions` true and false.

| Model | Characters, true and false |
| --- | --- |
| Opus 5.6 | 10,692 and 10,692 |
| Opus 5.5 | 10,026 and 10,026 |
| Fable 5.2 | 14,510 and 14,510 |
| Control, full prompt forced with `CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT=0` | 32,290 and 28,969 |

The value has an effect only on the full system prompt. The schema text now says so.

### Contradiction in interface-facts

The researcher agent says that the installed binary wins over a document. The `interface-facts` skill says to take the vendor's answer. A corrected sentence and one new case were tested with 3 runs per case on the old and the new text. On the new case, both rounds gave the right answer in 3 of 3 runs, but the skill never loaded there. So the model was right without the skill, and the runs say nothing about the new sentence. Without evidence for it, the change was taken back. The contradiction is still in the text.

## Skills that list steps

Question: which skills spell out steps that a check already covers? Words are those of the instructions in `skill.yaml`.

| Skill | Words | Finding |
| --- | --- | --- |
| `orchestration` | 1,711 | Stays until STEER-IT ships its own text (basicly-p2eti4a.77679) |
| `create-verification-skill` | 1,401 | A list of requirements and one proof run, not small steps |
| `north-star` | 1,397 | About 90 words under "Common failures" repeat its own rules. No run shows harm, so it stays |
| `work-tracker` | 1,038 | The commands refuse a missing step. The text says how to pass |
| `swarm` | 915 | Says who decides: a fresh agent judges a disputed finding |
| `root-cause` | 873 | Tests for a cause chain, not steps |

## Effort pins

The guide says that a level does not give the same amount of thinking as on Opus 5.5. Eight agents pin `high` and run on the `opus` alias. Try these two first, because they run most:

| Agent | Uses in 28 days | Try |
| --- | --- | --- |
| `reviewer` | 926 | `medium` against `high` |
| `researcher` | 217 | `medium` against `high` |

How to tell: give both levels the same diffs with known defects, or the same questions with known answers. Compare the defects found, the tokens and the wall time. Keep `high` when `medium` misses a defect that `high` finds. The trial can mislead when the diffs are small or the defects are easy. The main sessions stay at `high` by decision of the principal. No pin changed in this pass.

## Loaded size

Measured on the first request of `claude -p "Reply with the word ok." --model claude-opus-5-6 --output-format json` in the lane with a clean tree. The request body comes from `CLAUDE_CODE_ENABLE_TELEMETRY=1 OTEL_LOGS_EXPORTER=console OTEL_LOG_RAW_API_BODIES=file:DIR`.

| Part | Before | After |
| --- | --- | --- |
| First request, input tokens | 48,900 | 48,865 |
| Catalog skills listed | 34 | 31 |
| Catalog skill listing, characters | 6,458 | 5,952 |
| Codex skill listing in the lane, characters | 10,262 | 9,450 |

The request also holds text that changes between two runs, such as the last five commit subjects. So 35 tokens are within the noise, and only the smaller listing is certain. This does not settle basicly-75kzbd6. The Codex figures come from `basicly catalog lint` and depend on the path of the folder.

The skills are `agent-mail`, `harness-client` and `retention-probe`. They had no use on Claude Code or Codex in 28 days (`.scripts/skill_use.py --days 28`), and no agent preloads them. The catalog keeps them, so a consumer can still name them. `skill-creator` had no use either, but `best-practices-audit` links to one of its files, so it stays. This change fails when a person here needs one of them: the skill is then missing until `basicly.toml` names it again.

The same command in an empty folder gives 30,668 tokens. The tools of the CLI, plugins and personal files make up most of that, and this repository cannot cut them. The Codex listing is still over its budget of 7,600 characters.

## Evals of the changed skills

Run with `claude plugin eval` on Opus 5.6, 3 runs per case, no baseline arm. The score is the number of passed behavior checks. A small model judges them from the last message only.

| Skill | Old text | New text |
| --- | --- | --- |
| `orchestration` (4 cases, only the command name changed) | 14 of 36 | 13 of 36 |
| `interface-facts` (4 cases, change taken back) | 15 of 24 | 15 of 24 |

The skill fired in every run of the existing cases and in no run of the new `interface-facts` case. The scores are low before and after, and a difference of 1 in 36 is within the noise of 3 runs. The cause of the low scores was not examined. The cases allow no shell command, so a check that needs one can fail for that reason. The two rounds were 48 runs and cost 7.93 USD as the CLI reports it.

The texts P1 and P3 were run in the same way, old text against new text, on 2026-12-22.

| Skill | Old text | New text | Fired, old and new |
| --- | --- | --- | --- |
| `plain-english` (5 cases, P1) | 18 of 27 | 17 of 27 | 10 of 15 and 9 of 15 |
| `release-process` (3 cases, P3) | 6 of 12 | 6 of 12 | 9 of 9 and 9 of 9 |

The difference of 1 in 27 is within the noise of 3 runs. In `plain-english`, task 2 rose from 1 to 3 of 6, task 4 fell from 6 to 5 of 6, and task 5 fell from 2 to 0 of 6, where the skill fired in 1 run before and in none after. The description that decides on firing did not change. No case of `release-process` holds an "Ask first" list, so these runs do not test the new sentence of P3. P2 changes only the output style, which has no eval. The two rounds were 48 runs and cost 3.84 USD as the CLI reports it.

## Comparison with /doctor prompt-audit

A session can run it: `claude -p "/doctor prompt-audit" --model claude-opus-5-6 --permission-mode plan`. It gave 28 findings, 19 with a proposed edit, in 8.8 minutes for 7.12 USD. Nothing was applied. This pass had found none of the contradictions between two files, because its searches look for one phrase at a time.

| Finding of the audit | Checked against the source |
| --- | --- |
| `AGENTS.md` asks before a merge or release, `release-process` lets an agent publish | Confirmed. The ask-first list stays word for word, so this needed a decision (P3, applied) |
| `harness-loop` says that the verify step lands the branch | Confirmed. The code always refuses. Follow-up basicly-p2eti4a.99140 |
| The style and `plain-english` name ASD-STE100, the conventions forbid that claim | Confirmed (P1, applied) |
| `researcher` and `interface-facts` disagree | Confirmed. The test gave no evidence for a change, so it is open |
| The style asks for an update every few tool calls | Agrees with the guide (P2, applied) |
| The style wants one fact per sentence, no joined facts and at most three nouns in a row | Not changed. These rules shape sentences but drop no grammar. The principal set them, and no run compared the text without them |
| The style names no scope, so it can spread into documents for other readers | Not changed. No case was found, and the style holds 374 of at most 375 words |
| The style sets fixed counts, such as 1 to 3 sentences | Not changed. No run shows lost content |
| The description of `reviewer` names a retired agent | Not changed. A test requires it |
| Caps in `reviewer` and `swarm` | Kept. The reviewer cap has its own measurement (basicly-q3bbvu1) |
| `node` names the `wsl` skill, `tier-injection` tells its history | Not changed. The audit says that a consumer may need them |
| Personal memory files, workspace files and plugin files | Outside this repository. Reported, not changed |

## Proposals, approved and applied

These texts carry decisions of the principal. The principal approved all three as written on 2026-12-22, and basicly-p2eti4a.32043 applied them.

**P1. Name the style, not the standard.** `docs/architecture/conventions.md` allows no claim of conformance to ASD-STE100. The first version of this document proposed to drop the name. That advice was wrong: the guide for Fable 5.2 (`prompting-claude-fable-5-2.md`, read on 2026-12-22) recommends to write mostly in the style of ASD-STE100. To name the style is no claim of conformance.

```diff
--- a/.basicly/core/output-styles/tired-engineer/style.yaml
-  For a tired engineer. Answer first, corrections above it, every number marked. Tables compare, lists hold separate items. Plain words in every language, ASD-STE100 in English.
+  For a tired engineer. Answer first, corrections above it, every number marked. Tables compare, lists hold separate items. Plain words in every language, the style of ASD-STE100 in English.
-  Answer in the language of the question. ASD-STE100 is the English form of these rules.
+  Answer in the language of the question. In English, follow the style of ASD-STE100.
--- a/.basicly/core/skills/plain-english/skill.yaml
-  Write ASD-STE100 Simplified Technical English:
+  Write mostly in the style of ASD-STE100 Simplified Technical English:
```

**P2. Tie the updates to events.** This can fail on a long part, where the reader then sees nothing.

```diff
--- a/.basicly/core/output-styles/tired-engineer/style.yaml
-  - In long work, say in one line what you will do before the first tool call. Every few tool
-    calls, give a one-line update.
+  - In long work, say in one line what you will do before the first tool call. Give a one-line
+    update at each new part.
```

**P3. Say which text decides on a release.** `AGENTS.md` lists merge, tag and release under "Ask first". `release-process` says that an agent may cut, tag and publish without the approval of a person (basicly-1p8da4b). One new sentence at the end of that rule now says which text wins. This can fail in a repository whose list names a release but whose owner wants releases without a question.

```diff
--- a/.basicly/core/skills/release-process/skill.yaml
+ Where the repository's own instructions list a release under "Ask first", that list wins: get the approval first.
```

## Follow-up records

- basicly-p2eti4a.64980: the best-practices audit still fetches the Opus 5.5 page. The change was written and taken back, because the stored clean-room scan of that skill needs a source copy that is not on this machine.
- basicly-p2eti4a.99140: the landing text of `harness-loop`.
- basicly-p2eti4a.82522: the model anchors still name Opus 5.5 and Sonnet 5.5.

## What this pass does not establish

- The effect of Opus 5.6 on long sessions. The model was one day old, and the work sample is small.
- Behavior on Codex and Copilot. Only the text that they share was read.
- The effect of P2 and P3 on behavior, and of a lower effort level. The evals of P1 show no clear change.
- Calculations, indented blocks and word limits. No run tested them.
