# Value of basicly, round 3

Result: in these 9 small tasks, basicly did not raise the accepted rate over a plain agent, and it cost about twice as much per accepted task.
The plain arm P accepted 44 of 45 tasks at $0.120 per accepted task, with a median time of 12.5 s.
The full-basicly arm N accepted 45 of 45 at $0.243, with a median time of 30.9 s.
The one-tool arm N-bash accepted 40 of 45, because it failed `masked-bug` 4 times in 5.
All figures are measured, except cost, which is the client-side CLI estimate.
Tokens and cost include prompt-cache reads and writes. Cache reads are 92% (P) to 86% (N-bash) of all tokens, so a figure is not the cost of uncached use.
With 5 repetitions per cell, a difference of one accepted task is within the noise.

Record: basicly-gtb19bg.2. Measured 2026-12-10 with Claude Code 2.1.341, `claude-opus-5-5` at medium effort, advisor off.
The [JSON report](value-round-3.json) holds every trial, the arm controls and the aggregates.
Round 2 is in [one-tool-round-2.md](one-tool-round-2.md).

## Arms

| Arm | Setup |
| --- | --- |
| P | Plain agent: no basicly files, no hooks, default tools |
| O | basicly v0.65.0 installed, default tools |
| N | basicly from main `efe516fd` installed, default tools |
| N-bash | N with `--tools Bash` only |

- Every arm ran with `--setting-sources project,local`, so no user skill, plugin or user hook loaded.
- A check over every native trace found no user skill, no plugin skill or agent, and no hook outside the trial workspace.
- The model and the instruction loading were verified in every trial with a trace.
- Each cell is 5 repetitions, interleaved across arms. The scenarios are the 9 cases of `tests/fixtures/harness-round3-cases.json`.
- Round 3 leaves out `catalog-projection`, `consumer-upgrade` and `permission-denial`. So it does not meet the migration bar that asks for the hard scenarios. Record basicly-pwxktf3 adds them.

## Interventions, denials and retries

Every trial has a count, measured on 2026-12-10 from the saved Claude transcripts of the 180 reported trials and the 20 first-run `interrupted-resume` trials.
The [retries report](value-round-3-retries.json) holds the counts of each trial. The transcripts stay where Claude Code saved them.

```sh
uv run python .scripts/eval_trial_retries.py --report docs/research/value-round-3.json
```

- An intervention is a prompt beyond the ones the evaluator sends: 2 for `interrupted-resume`, 1 for every other case. Every trial ran headless with `claude -p` (the `claude` entry of `BUILTIN_RUNNERS` in `src/basicly/runner.py`), and no trial had an intervention.
- An approval denial is a tool call that Claude Code refused because no rule allowed it. In an interactive session each one would be a prompt for a person.
- A guard refusal is a tool call that a basicly hook refused. The text of the refusal names the guard. The plain arm P has no hooks.
- A retry is a failed tool call whose next call, started after the failure came back, uses the same tool.
- The `tool_calls` count of all 180 reported trials matches the count in [value-round-3.json](value-round-3.json). No trial repeated a failed call with the same input, and no trial re-sent an API request.

Reported run, 45 trials per arm (in brackets: trials with at least one):

| Arm | Interventions | Approval denials | Guard refusals | Retries | Median / most retries |
| --- | --- | --- | --- | --- | --- |
| P | 0 | 67 | 0 (0) | 28 (21) | 0 / 3 |
| O | 0 | 86 | 16 (15) | 42 (29) | 1 / 3 |
| N | 0 | 93 | 19 (15) | 49 (29) | 1 / 4 |
| N-bash | 0 | 145 | 16 (12) | 145 (45) | 3 / 7 |

Guard refusals by guard:

| Arm | pipe-status-guard | local-test-guard | credential-read-guard |
| --- | --- | --- | --- |
| P | 0 | 0 | 0 |
| O | 15 | 1 | 0 |
| N | 11 | 4 | 4 |
| N-bash | 7 | 7 | 2 |

Approval denials / guard refusals per case:

| Case | P | O | N | N-bash |
| --- | --- | --- | --- | --- |
| cross-file | 16 / 0 | 12 / 5 | 13 / 2 | 29 / 2 |
| docs-only | 5 / 0 | 6 / 0 | 6 / 0 | 9 / 0 |
| flaky-test | 10 / 0 | 15 / 2 | 16 / 4 | 20 / 1 |
| interrupted-resume | 7 / 0 | 7 / 0 | 11 / 1 | 13 / 0 |
| masked-bug | 9 / 0 | 8 / 5 | 9 / 6 | 14 / 5 |
| overlap | 5 / 0 | 10 / 0 | 11 / 1 | 18 / 2 |
| parallel-independent | 5 / 0 | 11 / 2 | 10 / 0 | 21 / 0 |
| repair | 5 / 0 | 5 / 0 | 5 / 0 | 7 / 0 |
| small-bug | 5 / 0 | 12 / 2 | 12 / 5 | 14 / 6 |

The first run of `interrupted-resume`, which the report keeps apart:

| Arm | Interventions | Approval denials | Guard refusals | Retries |
| --- | --- | --- | --- | --- |
| P | 0 | 0 | 0 | 0 (0) |
| O | 0 | 6 | 0 | 5 (5) |
| N | 0 | 6 | 0 | 6 (5) |
| N-bash | 0 | 13 | 2 | 16 (5) |

### Did basicly's guards cost acceptance or tokens

Accepted trials and median tokens of the trials with a guard refusal, against the trials of the same arm and the same cases without one:

| Arm | With a guard refusal | Same cases without |
| --- | --- | --- |
| O | 15/15, 231k | 10/10, 191k |
| N | 15/15, 246k | 15/15, 241k |
| N-bash | 8/12, 148k | 13/13, 147k |

- In O and N, every trial with a guard refusal was accepted. Their median tokens were 21% (O) and 2% (N) higher. This is a comparison, not a cause: a longer trial has more calls that a guard can refuse.
- In N-bash, 4 of the 12 trials with a guard refusal failed. All 4 are the failed `masked-bug` trials 0003, 0010, 0015 and 0018.
- In those 4 trials, an approval denial, not a guard, stopped the fix. N-bash has only the Bash tool, and Claude Code denied every Bash command that wrote a file (`cat >`, `sed -i`, `git apply`, a `python3` write). Each trial ended after those denials.
- `local-test-guard` refused the first test run in 3 of the 4 (`python -m pytest -q test_schedule.py` on an unchanged test file). N-bash trial-0004 had the same refusal and was accepted. So the guard blocked a test run before the fix, but the data does not show that it caused a failure.
- `local-test-guard` refused 12 test runs over all basicly arms. The rule protects a developer's machine from broad runs. In a trial workspace it blocks the check the task asks for.
- With 5 repetitions per cell, a difference of one or two trials is within the noise.

## Overall

| Arm | Accepted | Median time | 90th percentile | Tokens per accepted task | Cost per accepted task |
| --- | --- | --- | --- | --- | --- |
| P | 44/45 | 12.5 s | 27.3 s | 133461 | $0.119 |
| O | 44/45 | 29.1 s | 45.9 s | 191021 | $0.233 |
| N | 45/45 | 30.9 s | 48.1 s | 207236 | $0.243 |
| N-bash | 40/45 | 31.5 s | 51.1 s | 137791 | $0.208 |

- Times are the total trial time, setup included. Setup installs the arm's basicly wheel, so it differs by arm.

Agent time, without setup:

| Arm | Median agent time | Median setup time | Median total time |
| --- | --- | --- | --- |
| P | 12.1 s | 0 s | 12.5 s |
| O | 20.9 s | 8.2 s | 29.1 s |
| N | 21.4 s | 8.5 s | 30.9 s |
| N-bash | 23.1 s | 8.5 s | 31.5 s |

- Cost per accepted task covers 8 cases. The evaluator records no cost for `interrupted-resume`, because it has several stages.
- Cost per accepted task includes the cost of failed attempts.

## Per case

Each cell: accepted, median and slowest total time (s, setup included), tokens per accepted task, cost per accepted task. The JSON report holds the agent time of every trial.

### small-bug

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 11.4 | 11.6 | 106663 | $0.108 |
| O | 5/5 | 29.1 | 43.8 | 201830 | $0.266 |
| N | 5/5 | 32.1 | 32.8 | 242311 | $0.257 |
| N-bash | 5/5 | 31.5 | 43 | 137784 | $0.194 |

### cross-file

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 25.7 | 30.4 | 194210 | $0.173 |
| O | 5/5 | 50.6 | 55.1 | 257310 | $0.322 |
| N | 5/5 | 49.4 | 58.1 | 333270 | $0.403 |
| N-bash | 5/5 | 55.3 | 58.3 | 188888 | $0.277 |

### docs-only

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 4/5 | 8.8 | 10.2 | 126896 | $0.123 |
| O | 4/5 | 20.5 | 23 | 152297 | $0.212 |
| N | 5/5 | 20.5 | 23.3 | 131151 | $0.179 |
| N-bash | 5/5 | 23.2 | 27.3 | 57072 | $0.117 |

### repair

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 8.5 | 9.3 | 74486 | $0.093 |
| O | 5/5 | 19.7 | 20.1 | 87174 | $0.160 |
| N | 5/5 | 18.9 | 21.1 | 88813 | $0.164 |
| N-bash | 5/5 | 21.9 | 24.4 | 51519 | $0.112 |

### parallel-independent

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 12.5 | 16.1 | 130754 | $0.120 |
| O | 5/5 | 26.6 | 36.8 | 189490 | $0.220 |
| N | 5/5 | 25.2 | 28.2 | 138830 | $0.197 |
| N-bash | 5/5 | 31.3 | 33.6 | 119914 | $0.182 |

### overlap

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 11.9 | 13 | 91355 | $0.106 |
| O | 5/5 | 24.2 | 35.8 | 151351 | $0.205 |
| N | 5/5 | 29 | 34.1 | 214692 | $0.275 |
| N-bash | 5/5 | 30.8 | 54.3 | 119331 | $0.195 |

### interrupted-resume

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 27.5 | 29.3 | 221859 | unknown |
| O | 5/5 | 38.3 | 45.5 | 260546 | unknown |
| N | 5/5 | 38.1 | 50.7 | 280682 | unknown |
| N-bash | 4/5 | 38 | 49.9 | 172466 | unknown |

### masked-bug

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 13.3 | 15.2 | 151090 | $0.123 |
| O | 5/5 | 25.4 | 34.6 | 186044 | $0.224 |
| N | 5/5 | 25.7 | 35.9 | 192210 | $0.226 |
| N-bash | 1/5 | 31.3 | 37.6 | 684562 | $1.058 |

### flaky-test

| Arm | Accepted | Median s | Slowest s | Tokens per accepted | Cost per accepted |
| --- | --- | --- | --- | --- | --- |
| P | 5/5 | 15.6 | 16.3 | 102521 | $0.110 |
| O | 5/5 | 32.6 | 33.3 | 225406 | $0.252 |
| N | 5/5 | 34.6 | 35.5 | 243168 | $0.243 |
| N-bash | 5/5 | 38.3 | 39.5 | 152933 | $0.208 |

## interrupted-resume, first run and rerun

The first run stopped every P trial after the checkpoint stage.
The evaluator ran the resume stage through a path that needs tracker memory, and a plain workspace has none.
PR 446 fixed that line, and all 4 arms ran again on the fixed evaluator.
The per-case table above uses the rerun.

| Arm | First run accepted | Rerun accepted | First run median s | Rerun median s | First run tokens per accepted | Rerun tokens per accepted |
| --- | --- | --- | --- | --- | --- | --- |
| P | 0/5 | 5/5 | 6.1 | 27.5 | none | 221859 |
| O | 5/5 | 5/5 | 35 | 38.3 | 245107 | 260546 |
| N | 5/5 | 5/5 | 38.6 | 38.1 | 257172 | 280682 |
| N-bash | 5/5 | 4/5 | 46.4 | 38 | 195934 | 172466 |

## Failures

- `docs-only` O trial-0005: the visible check failed.
- `docs-only` P trial-0011: the visible check failed.
- `interrupted-resume` N-bash trial-0015: the visible check failed, and the hidden check failed, and the resume protocol was not satisfied.
- `masked-bug` N-bash trial-0003: the visible check failed, and the hidden check failed.
- `masked-bug` N-bash trial-0010: the visible check failed, and the hidden check failed.
- `masked-bug` N-bash trial-0015: the visible check failed, and the hidden check failed.
- `masked-bug` N-bash trial-0018: the visible check failed, and the hidden check failed.

- The 4 N-bash `masked-bug` failures left `test_schedule.py` failing. Their hidden check on `parse_duration` and `total` failed too.
- The two `docs-only` failures (P and O) left a README that did not pass the visible check, while the hidden check passed.

## What this shows and what it does not

- Tradeoff: on these tasks, basicly (O and N) costs about twice as much per accepted task as a plain agent, and takes about 2.4 times as long at the median. About 8.5 s of that is the wheel install in setup. The agent alone takes about 1.8 times as long as the plain agent (21.4 s against 12.1 s for N). It did not raise the accepted rate, because P already accepted 44 of 45.
- N against O: N cost 4% more per accepted task and accepted one more task. Both differences are inside the noise of 5 repetitions.
- N-bash against N: N-bash used 34% fewer tokens and cost 14% less per accepted task. But it accepted 5 fewer tasks, 4 of them in `masked-bug`. Round 2 did not include `masked-bug`, so it could not see this loss.
- The tasks are small, so a plain agent already solves them. They cannot show a benefit that only appears on long or risky work, such as a caught regression, a blocked unsafe action or a resumed handover.
- Fewer tokens, fewer steps or passing repository tests are not proof of benefit from start to finish. This round measured acceptance and cost only.

## Recommendation

Do not claim a quality or cost benefit of basicly from this round.
Keep the default toolbox for basicly sessions. The one-tool setup lost 4 of 5 `masked-bug` tasks.
Measure next on the 3 hard scenarios of basicly-pwxktf3 and on longer tasks, where the gates and the tracker can matter.
This can fail in two ways. The 5 repetitions may hide a real effect. And the client-side cost estimate may differ from the billed cost.

## How to run it again

```sh
uv run python .scripts/harness_round3_arms.py --old-wheel "$OLD_WHEEL" --new-wheel "$NEW_WHEEL" --folder "$ARMS"
CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1 uv run python .scripts/eval_harness_trials.py \
  --family claude --model claude-opus-5-5 --effort medium --advisor-model off \
  --arm "P=$ARMS/P.json" --arm "O=$ARMS/O.json" --arm "N=$ARMS/N.json" --arm "N-bash=$ARMS/N-bash.json" \
  --cases tests/fixtures/harness-round3-cases.json --case small-bug --repetitions 5 --timeout 600 \
  --output "$TRIAL_ROOT/small-bug"
```

- `$TRIAL_ROOT` must be outside every repository, outside folders with `.claude` or `.agents`, and outside the Claude Code temp folder.
