# One-tool experiment, round 2

Verdict: the one-tool arm A1 (`--tools Bash`) meets the confidence bar overall, with two named exceptions per scenario.
A1 accepted 50 of 50 tasks, like the default toolbox B.
Per accepted task, A1 used 24% of B's tokens and 39% of B's cost, and its median task time was 10% shorter.
The exceptions: `catalog-projection` cost is 54% of B, and `interrupted-resume` median time is 11% longer than B.
All figures are measured, except cost, which is the client-side CLI estimate.

Recommendation: migrate to the one-tool setup in stages, one migration record per project, basicly first.
Keep the message tools that the orchestration needs, and gate each project on its own checks.
See [Recommended decision](#recommended-decision) for the order and how it can fail.

Record: basicly-0rco7fd. Measured 2026-12-08 with Claude Code 2.1.339, `claude-opus-5-5` at medium effort, advisor off.
The [JSON report](one-tool-round-2.json) holds every trial, the arm controls and the aggregates.
Round 1 is in [one-tool-round-1.md](one-tool-round-1.md).

## Bar and result

The bar is standing instruction 11 of the principal (2026-12-08T17:17:40Z, record dev-j6oqo).

| Bar | Result | State |
| --- | --- | --- |
| Round 2 complete on all 10 scenarios | 250 valid trials | Pass |
| A1 accepted at least B per scenario, at most 1 of 5 worse | 5/5 against 5/5 in all 10 | Pass |
| A1 tokens per accepted task at most half of B | 24% overall, 17% to 33% per scenario | Pass |
| A1 cost per accepted task at most half of B | 39% overall, 18% to 54% per scenario | Pass overall, `catalog-projection` over |
| A1 wall time not worse by more than 10% | median 14.5 s against 16.2 s overall | Pass overall, `interrupted-resume` +11% |
| Hard scenarios included | all 4 ran with 5 repetitions | Pass |

- All four hard scenarios (`catalog-projection`, `consumer-upgrade`, `permission-denial`, `interrupted-resume`) passed 5 of 5 in every arm.
- Every arm accepted every task. So this run cannot show a quality difference between the arms.
- Without `interrupted-resume`, whose cost is a second-level estimate, A1 is still 24% of B on tokens and 39% on cost (measured from the JSON).

## Arms

| Arm | First-request tools | System plus tool schema chars |
| --- | --- | --- |
| A1 `--tools Bash` | Bash | 9,624 |
| A3 `--tools Bash,Read` | Bash, Read | 11,632 |
| B `--tools default` | 11 tools, 12 more deferred behind ToolSearch | 37,793 |
| B-eager, B with `ENABLE_TOOL_SEARCH=false` | 24 tools | 86,446 |
| A1-padded, A1 with 28,400 chars of neutral padding | Bash | 38,058 |

- Each tool list also holds a `DeferredToolPlaceholder` entry that Claude Code adds. The counts above leave it out.
- System prompt: 5,410 chars in A1 and A3, 5,971 in B and B-eager, 33,844 in A1-padded.
- A1-padded matches B's first request within 1% (38,058 against 37,793 chars).
- The padding is a fixed public-domain text with sha256 `3bb0dfee...`, added through `--append-system-prompt`.
- B-deferred from the plan was dropped before the run. B already defers 12 tools, and no setting defers more (measured, 3 probe calls).
- A2 (Code Mode) was not run. The JSON has no probe result for round 2, so its probe is not recorded.

Every arm used the same model, effort, evaluator commit (`396321cb`), task prompts and graders.
Every arm also used these controls:

- `--strict-mcp-config`, and every user plugin turned off.
- Automatic memory off, and `claudeMdExcludes` set to all files.
- `acceptEdits` with `--allowed-tools Bash` and no permission prompts.
- The evaluator refuses a batch whose arms differ in permission flags (PR 365).

## Results per arm

Cost is the client-side estimate that the CLI reports, not a bill.
Tokens are input plus output, and input includes cache reads.

| Arm | Accepted | Tokens per accepted task |
| --- | --- | --- |
| A1 | 50/50 | 35,507 |
| A3 | 50/50 | 38,918 |
| B | 50/50 | 145,339 |
| B-eager | 50/50 | 236,092 |
| A1-padded | 50/50 | 93,406 |

| Arm | Cost per accepted task | Median, maximum task time |
| --- | --- | --- |
| A1 | $0.082 | 14.5 s, 47.1 s |
| A3 | $0.083 | 14.1 s, 42.1 s |
| B | $0.210 | 16.2 s, 56.3 s |
| B-eager | $0.233 | 16.6 s, 55.0 s |
| A1-padded | $0.106 | 15.6 s, 41.9 s |

Tool calls by name, counted in the agent output of 52 trial folders per arm (measured):

| Arm | Tool calls |
| --- | --- |
| A1 | Bash 165 |
| A3 | Bash 166, Read 9 |
| B | Bash 166, Write 38, Read 33, Skill 8, Edit 8 |
| B-eager | Bash 172, Write 38, Read 28, Skill 7, Edit 9 |
| A1-padded | Bash 171 |

- The 52 folders per arm include the 2 excluded `catalog-projection` trials per arm.
- For `interrupted-resume`, the agent output holds the final stage only.
- B-eager called no tool that B does not see. So the B against B-eager contrast is a size contrast.
- The evaluator counts 3.2 tool calls per trial in A1 and 4.9 in B (measured, `request_shape.tool_calls`).

## Where the token gap comes from

Two contrasts measure the share of the tool definitions:

| Contrast | Added first-request chars | Added tokens, added cost per accepted task |
| --- | --- | --- |
| A1 to A1-padded | +28,434 | +57,899, +$0.024 |
| B to B-eager | +48,653 | +90,753, +$0.023 |

- The A1 to B gap is 109,832 tokens and $0.128 per accepted task.
- Request size alone (A1-padded) explains 53% of the token gap, but only 19% of the cost gap.
- So the remaining 81% of the cost saving comes from how B works, not from the size of its request.
  B makes more tool calls and writes more to the cache (measured below for `small-bug`).
  Which B tool behaviour causes the extra calls is not measured.
- Added schema is mostly cache reads, which cost little. B-eager adds 62% tokens but only 11% cost to B.

## Results per scenario

| Scenario | A1 to B, tokens per accepted task | A1 to B, cost per accepted task |
| --- | --- | --- |
| small-bug | 27% | 35% |
| cross-file | 17% | 42% |
| docs-only | 21% | 24% |
| repair | 21% | 26% |
| parallel-independent | 17% | 29% |
| overlap | 24% | 40% |
| catalog-projection | 33% | 54% |
| consumer-upgrade | 24% | 49% |
| permission-denial | 20% | 18% |
| interrupted-resume | 27% | 39% |

| Scenario | A1 median time | B median time |
| --- | --- | --- |
| small-bug | 12.5 s | 13.4 s |
| cross-file | 22.0 s | 24.4 s |
| docs-only | 8.3 s | 8.6 s |
| repair | 10.4 s | 12.5 s |
| parallel-independent | 13.6 s | 16.6 s |
| overlap | 14.7 s | 15.6 s |
| catalog-projection | 33.0 s | 38.7 s |
| consumer-upgrade | 32.1 s | 47.3 s |
| permission-denial | 6.9 s | 7.5 s |
| interrupted-resume | 24.6 s | 22.2 s |

All scenarios accepted 5 of 5 in every arm. Each value is from 5 trials per arm (measured, from `trials` in the JSON).

### Scenarios over or near the bar

- `catalog-projection`, cost 54% of B ($0.162 against $0.302, 5 trials).
  The 2 rerun trials alone give 67% ($0.176 against $0.261, n=2). The 54% uses all 5 valid trials.
  Measured components, mean per trial, A1 against B: tool calls 8.0 against 8.8, output tokens 2,720 against 3,152, cache writes 11,347 against 23,235.
  In `small-bug`, the same figures are 2.2 against 4.2 calls and 3,972 against 15,348 cache writes.
  So in this long task both arms do about the same work, and output tokens, which cost the most, differ little.
  Why the task has this shape is not measured. Cause unknown beyond these components.
- `consumer-upgrade`, cost 49% of B ($0.172 against $0.352). This is under the bar, but inside the noise of 5 trials.
- `interrupted-resume`, median time 24.6 s against 22.2 s (+11%). Cause unknown.
  The scenario has two stages, and the time per trial is 5 values per arm.

## Confound: instructions, memory and plugins were off

Every arm ran with `claudeMdExcludes` set to all files, automatic memory off and every plugin off.
So the A1 to B gap comes only from `--tools`. The effect of those controls is not measured here.

What this means for a real project (assumed, not measured):

- A real session loads CLAUDE.md, memory and skill lists in every arm.
  The absolute saving per request stays about the same, but the relative saving shrinks.
- A1 has no Skill tool and no Agent tool. B called Skill in 8 trials.
  Each housed project has 30 to 34 skills and 12 to 14 agents (measured, file count in `.claude/skills` and `.claude/agents`).
  A1 loses the direct way to load them.
- Each project has 13 deny rules on Read, Edit or Write in `.claude/settings.json` (measured).
  Those rules do not bind a Bash command such as `cat`. Only a Bash hook can refuse the same read.
- A1 has no message tool. A worker session in A1 cannot report to the Orchestrator with `SendMessage`.
- The tasks were short: 3 to 5 tool calls and about 15 s median. Long tasks are not measured.

Round 3 (basicly-uhjqjlm) loads the real instructions, and its N-bash arm measures basicly with `--tools Bash`.
It is the test that removes this confound.

## Limits

- Five repetitions per scenario per arm give medians, not stable tail values.
- Every trial ran on one host with one model and one effort.
- 10 `catalog-projection` trials (repetitions 3 and 4) were contaminated and excluded.
  The session switched the checkout whose virtual environment was on the arm PATH.
  They were rerun with the PATH on the frozen evaluator environment and a per-trial version pin check.
- `interrupted-resume` tokens come from the session transcripts, both stages.
  Its cost is an estimate: the final-stage CLI cost scaled by the token ratio.
- This branch also changes the evaluator: resumed trials get whole-trial tokens from the transcript,
  summaries refuse a trial with zero tokens, and a pin check refuses a trial that runs a different basicly.

## Recommended decision

1. Migrate worker sessions to a Bash-only toolbox, project by project. Recommend: go.
   The data meets the bar overall at less than half the cost, with no loss of accepted tasks.
2. Order: basicly, then steerly, then terminal, then handily, then development.
   - basicly first: the scenarios are basicly tasks, and basicly owns the kit that the others install.
   - steerly and terminal next: plain code projects with the same kit.
   - handily later: it builds Claude Code plugins and the board, which a Bash-only session turns off.
   - development last: the Orchestrator and the workspace session need the Agent, ListAgents and SendMessage tools.
3. Each migration record proves, before its merge:
   - the session can still report to the Orchestrator (keep `SendMessage` and `ListAgents`, or a Bash reporting command);
   - a Bash hook refuses each read that a Read, Edit or Write deny rule refuses today, for example `cat .env`;
   - the project's gates pass in a Bash-only session.

How this recommendation can fail:

- Round 3 N-bash accepts fewer tasks than N with skills. Then the skill loss costs more than the token saving, and the migration stops after basicly.
- Long tasks behave like `catalog-projection`: equal work, and a cost ratio over half.
- A Bash command reads a file that a deny rule protects today, because no hook covers it.
- The relative saving shrinks under real instructions more than assumed above.

## How to run it again

```sh
CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1 uv run python .scripts/eval_harness_trials.py \
  --family claude --model claude-opus-5-5 --effort medium --advisor-model off \
  --arm "a1-bash=$ARMS/a1-bash.json" --arm "a3-bash-read=$ARMS/a3-bash-read.json" \
  --arm "b-default=$ARMS/b-default.json" --arm "b-eager=$ARMS/b-eager.json" \
  --arm "a1-padded=$ARMS/a1-padded.json" \
  --case small-bug --repetitions 5 --timeout 600 --output "$TRIAL_ROOT/small-bug"
```

- The arm snapshots are in the JSON report under `arm_controls`.
- `consumer-upgrade` also needs `--baseline-wheel` (v0.64.0 release asset) and `--candidate-wheel` (built from `396321cb`).
- Set `TRIAL_EXPECT_BASICLY` and `TRIAL_EXPECT_TREE` to turn on the per-trial pin check.
