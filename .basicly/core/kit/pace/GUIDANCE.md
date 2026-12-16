---
name: usage-pace
description: Read the pace of each usage window and one advice - start, hold or finish - before the limit stops the work. Use when another task or agent may start, before a long task, when the user asks how much usage is left, or when a limit may stop the work before it is saved.
---

# Usage pace

**One command tells if more work fits into the usage window.** It reads numbers that the host
already wrote on this machine. It makes no network call and reads no credential file.

```sh
python3 .basicly/kit/pace/cli.py                 # each host that has a source
python3 .basicly/kit/pace/cli.py --host claude   # one host
python3 .basicly/kit/pace/cli.py --json          # the schema basicly.pace.v1
```

## What to do with the advice

| Advice | Do this |
| --- | --- |
| `start` | More work fits. Take the next task. |
| `hold` | Complete the work that runs. Start no other task or agent until the command says `start` again. |
| `finish` | Save the work now: commit it, or write down its state and the next step. Then stop. Do not start the next task, also when it is small. |
| `unknown` | No window has a usable reading. Use the fix that the line names. Do not guess a number. |

## Rules

- **Read the advice of your own host.** Each host has its own account, so the output has one
  advice per host. An advice for `codex` says nothing about `claude`.
- **Ask again before each new task or agent.** A reading of Claude Code is usable for 10 minutes and a
  reading of Codex for 6 hours.
- **Report `unknown` as unknown.** It is not zero and it is not permission to start.
- **The percent is for the whole account.** Other sessions and other machines use the same
  window.

The kit README, in the folder of `cli.py`, tells how to record the numbers of Claude Code.
