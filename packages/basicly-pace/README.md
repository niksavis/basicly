# basicly-pace

**A limit must not stop the work before it is saved. This command shows how fast each usage
window fills and gives one advice per host: `start`, `hold` or `finish`.** It needs no `basicly`:
standard library only, no third-party package, no network and no credential file.

```console
$ uvx --from git+https://github.com/niksavis/basicly#subdirectory=packages/basicly-pace basicly-pace
codex
  weekly: 70.0% used, burn 0.6%/h (window average), 98.0% at the reset 2026-12-18 11:08 UTC (in 2d00h), read 10m ago
  advice: hold: do not start more work (decided by the weekly window)
```

The numbers in this example are invented. `--json` prints the schema `basicly.pace.v1`.

Codex needs no setup. For Claude Code, the status line must call
`basicly-pace record --host claude`. The kit README shows how to keep your own status line.
A window without a usable reading is `unknown`, with the reason and the fix.

`init` copies the kit into `.basicly/kit/pace` and writes the `usage-pace` skill, so an agent
asks before it starts more work.

Full reference, including the rule for the advice and the sources of each host:
[`kit/README.md`](../../.basicly/core/kit/pace/README.md).
