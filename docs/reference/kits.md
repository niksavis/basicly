# The kit commands

Four parts of basicly are packaged to stand alone: `basicly-tracker`, `basicly-comments`,
`basicly-tier` and `basicly-pace`. This page is the reference for their terminal surface — the installer
verbs they share, and the commands each one adds. The `basicly` engine's own surface is
[`cli.md`](cli.md).

**A kit is the same source either way.** `basicly install` materializes all four under
`.basicly/core/kit/<name>` as part of the catalog, and the engine's own hooks call them there.
A kit's own installer vendors that same source to `.basicly/kit/<name>` for a repository that
has no basicly. There is no second copy to drift. The tracker and the board are the
exception: they run from a user install, or from one `.basicly/<name>.pyz` file with
`--sandbox`.

## Getting a kit

**With basicly.** `basicly install` brings all four and wires the tier hook. It wires the
tracker's read-only `post-merge` reminder when `basicly.toml` sets `[tracker] fold_on_merge = true`.
The reminder reports the explicit compaction command without changing the ledger or creating
a commit. The engine folds
at the seam that commits tracker state, with a record id the commit-msg gate accepts.

**Without basicly.** One line each. The packages need Python 3.14 or later, which `uv` gets by itself:

```sh
uv tool install 'git+https://github.com/niksavis/basicly#subdirectory=packages/basicly-tracker'
basicly-tracker init
uvx --from git+https://github.com/niksavis/basicly#subdirectory=packages/basicly-comments basicly-comments init
uvx --from git+https://github.com/niksavis/basicly#subdirectory=packages/basicly-tier basicly-tier init
uvx --from git+https://github.com/niksavis/basicly#subdirectory=packages/basicly-pace basicly-pace init
```

`basicly-tracker init` sets the record id prefix from the repository folder name (lowercase letters and digits, at most 12) and prints the command that changes it.

After `init`, plain `python3 .basicly/kit/<name>/cli.py` runs the comments or pace kit with
no `uvx`, no network and nothing on `PATH`. The tracker runs as `basicly-tracker`, or as
`python3 .basicly/tracker.pyz` after `init --sandbox`.

The tracker and board installers add these options to `init` and `update`:

| Option | Behaviour |
| --- | --- |
| `--sandbox` | Write `.basicly/<name>.pyz` and repository guidance instead of using the user install; also moves a repository off the vendored folder |
| `--user` | Write or, with `uninstall`, remove the user skills in `~/.claude/skills/` and `~/.agents/skills/` |

## The four verbs every kit shares

| Command | Behaviour |
| --- | --- |
| `basicly-<kit> init [--into PATH] [--with-instructions]` | Vendor the kit into `.basicly/kit/<kit>`, write its skill into every agent skill root, and apply any host configuration the kit needs. Idempotent |
| `basicly-<kit> update [--into PATH] [--with-instructions]` | The same converge, reporting what changed |
| `basicly-<kit> uninstall [--into PATH]` | Remove only what `init` wrote, and nothing else |
| `basicly-<kit> status [--into PATH]` | Say whether the installed copy matches this one |

`--into` names the repository to install into; it defaults to the working directory.
`--with-instructions` also writes the kit's always-on block into whichever agent instruction
files already exist, inside a marked region `uninstall` removes byte for byte. Without the
flag `init` says the block is available and where to read it.

## What each `init` writes, and what `uninstall` takes back

| Kit | Files vendored | Skill roots | Host or repository configuration |
| --- | --- | --- | --- |
| `comments` | 12 | `.claude/skills/comments`, `.agents/skills/comments` | none |
| `tracker` | 24 | `.claude/skills/tracker`, `.agents/skills/tracker` | `.gitattributes` gains `events-*.jsonl` and `pending-*.jsonl`, each `-text merge=union`; `.gitignore` gains the snapshot, checkpoint and vendored-cache paths; an optional read-only `post-merge` reminder reports pending shards |
| `tier` | 7 | `.claude/skills/tier`, `.agents/skills/tier` | a `PreToolUse`/`Agent` hook in `.claude/settings.json`, pointing at the vendored hook |
| `pace` | 18 | `.claude/skills/pace`, `.agents/skills/pace` | none; `init --host` sets up one user, see below |

[measured 2026-09-16, `pace` 2026-12-16, by installing each kit from its own built wheel into a
fresh `git init` directory]

**The tracker writes its git attribute before the first kit file, and refuses to install at
all if it cannot**, because the parallel-append promise rests on `merge=union`.

**`uninstall` leaves no residue.** The vendored tree, both skill roots, the tier hook and the
tracker's own `.gitignore` and `.gitattributes` lines all go. An `Agent` hook somebody else
wrote is left alone. `tests/test_kit_consumer_install.py` pins each of those, per kit, against
a real wheel.

## `basicly-comments`

Refuses a prose comment in a code file, and removes one when asked. A directive a tool reads
— `noqa`, `nosec`, `type: ignore`, a shebang, a licence banner — is not prose and stays.

| Command | Behaviour |
| --- | --- |
| `basicly-comments check [--skip NAME] [paths ...]` | Report every prose comment and exit 1 when one is found. Paths are files or directories |
| `basicly-comments fix [--skip NAME] [paths ...]` | Remove every prose comment, leaving the directives |
| `basicly-comments languages` | Print every file extension the kit claims |

`--skip NAME` adds one directory name to the built-in skip list, and repeats.

## `basicly-tracker`

An append-only event ledger. Every verb takes the ledger `directory` as its first positional
argument, and `create` makes that directory if it does not exist.

| Command | Behaviour |
| --- | --- |
| `basicly-tracker create DIR --prefix P [--title T] [--field NAME=VALUE] [--status S]` | Mint a record id and append its first events. The prefix is the ledger's id namespace |
| `basicly-tracker child DIR PARENT [--title T] [--field NAME=VALUE] [--status S]` | The same, as a child of an existing record |
| `basicly-tracker show DIR RECORD` | One record's folded state and both edge directions |
| `basicly-tracker list DIR [--status S] [--limit N]` | The records the ledger holds |
| `basicly-tracker search DIR WORD [WORD ...] [--project NAME\|--own-project]` | At most ten records that hold every word, best first, each with the line that matched. Every project of the vault unless one is named. A Codex or Copilot session searches its own project only |
| `basicly-tracker ready DIR [--limit N]` | The ranked ready set: what can be worked on now |
| `basicly-tracker blocked DIR` | Each dispatchable record that is not ready, and what holds it |
| `basicly-tracker stats DIR` | Totals by status, ready and blocked |
| `basicly-tracker update DIR RECORD [--field NAME=VALUE] [--status S] [--add-label L] [--remove-label L]` | Change a record. Label flags accumulate against the record's own set; every other flag replaces |
| `basicly-tracker close DIR RECORD [RECORD ...] [--reason R]` | Close one or more records |
| `basicly-tracker comment DIR RECORD TEXT` | Append a comment |
| `basicly-tracker dep DIR RECORD TARGET [--type EDGE_TYPE]` | Add an edge. The types in use are `parent-child`, `blocks`, `related` and `discovered-from` |
| `basicly-tracker delete DIR RECORD` | Tombstone a record |
| `basicly-tracker compact DIR [--writer W]` | Fold pending writer shards into the trunk log and remove byte-identical copies from shards and trunk logs. Refuse differing copies before changing any file. `--writer` narrows the pending shards to one and repeats |
| `basicly-tracker shards DIR` | The pending writer shards the ledger holds, with the warn and refuse thresholds |
| `basicly-tracker dor DIR RECORD` | The definition of ready. Exit 0 when the record carries a trigger, acceptance criteria and requirements; exit 1 naming what is missing and how to state it |
| `basicly-tracker fsck DIR [--rebuild]` | Fold the whole log and report anything unparseable, broken or disagreeing with a derivative. Exit 0 clean, 1 a stale derivative, 2 a broken log. `--rebuild` writes every derivative again from the log first |
| `basicly-tracker acknowledge-loss DIR RECORD --sequence N --reason TEXT --evidence REF` | Append an audit of unrecoverable history. Repeat `--sequence` for the exact missing sequence set in ascending order. Repeat `--evidence` for historical references. The audit binds surviving history to its digest. `fsck` retains a warning; changed history and new gaps still fail |
| `basicly-tracker board DIR [--out PATH]` | Write one self-contained HTML page: the counts, the ranked ready set, what is blocked and what holds it, a bounded dependency drawing, and every record with what it owes |

A `--field` value is read as JSON when it parses as JSON, and as a string otherwise.

`create`, `child` and `update` also take `--description`, `--acceptance` and
`--requirements`, and every one of them reports what the record still **owes**. A record
is shaped when it carries a trigger in either story voice, acceptance criteria and
requirements. On an open record the criteria and requirements count only as those fields, and
a description that holds an `## Acceptance Criteria` or `## Requirements` heading is refused;
the sections are read only on a closed record, as evidence. `migrate-fields` moves them into
the fields for older open records. A placeholder counts as absent, and a ledger
`template.json` can extend or replace the rule. The engine's own readiness check calls the
same rule and adds only its per-type sections.

**The optional post-merge reminder is read-only and off by default.**
`init --fold-on-merge` reports pending shards on the default branch when there is local
work to push and no unrelated working-tree changes. It never folds, stages or commits,
so it does not launch commit hooks. Run the reported compaction command outside hooks;
every ledger read includes pending shards until then. The reminder honours
`core.hooksPath`, preserves foreign hook content, and `uninstall` removes its own marked block.

**`board` is a file, not a server.** It writes one HTML page with its style and its
dependency drawing inline — no script, no linked stylesheet, no network — so it opens
from disk and nothing about it updates on its own. The drawing is bounded: it takes whole
dependency clusters up to a cap and states how many records and edges it drew against how
many the ledger holds. A cluster larger than the cap is dropped whole rather than cut,
because a half-drawn cluster shows a blocked record with no arrow into it. The table
beneath carries every blocking pair either way.

**Requirements bind a record the kit minted, not one that predates the rule.** Every write
reports what a record `owed`; `dor` refuses on what is `blocking`, and the two differ only
for a record created before the rule existed, which reports its missing requirements
without being blocked for them. A trigger and acceptance criteria are required of every
open record either way.

**Many people share one ledger.** `assign` reserves a story for a person without changing
its status, `claim` also sets it to `in_progress`, and `unassign` gives it back. A story
that someone else holds is refused by name on both write routes, unless `--take` is given,
which the ledger records. In a vault, `claim` after `unassign --take` shares the queued
release first and then lands; when that share cannot finish, it exits 4 and names
`sync --vault URL`. `ready`, `show` and the board name each holder, mark a
reservation `stale` after `stale_days` with no event, and mark a story `contested` when two
people reserved it on different branches. The engine loop records the person who runs it
as the holder.

**`dor` is the gate.** `ready` leaves out a record labelled `refine`, and a record created
under the current rule that fails `dor`, but it still offers an older unshaped record; `dor`
exits non-zero on one that cannot be verified
against, which is what a hook or an agent skill calls before work starts.

## `basicly-tier`

A subagent declares a portable tier — `low`, `medium`, `high`, `maximum` — instead of a
provider model id, and the kit resolves it to the model that tier means for the host in play.
Two programs: a resolver anything can call, and an installer that wires the host.

### The resolver

| Command | Behaviour |
| --- | --- |
| `basicly-tier --host HOST [--name NAME]` | Resolve a tier to a concrete model and print JSON. Exit 0 with a `model` and an `alias`, or exit 1 with the `reason` it resolved nothing |

| Flag | Meaning |
| --- | --- |
| `--host {claude,codex,copilot}` | Required. The host surface to resolve for |
| `--name NAME` | Subagent name to look a definition up by |
| `--definition PATH` | Read the tier from this agent definition instead of looking one up |
| `--tier TIER` | Resolve this tier, outranking whatever the definition declares |
| `--default-tier TIER` | Tier to use for a definition that declares none |
| `--vendor VENDOR` | Override the host's default vendor |
| `--map PATH` | Path to `model-map.json`, overriding discovery |
| `--root PATH` | Directory to search from. Defaults to the working directory |

**It never substitutes a neighbouring tier.** An unavailable cell carries no model and the
resolver says which tier and which surface had none.

### The host installer

`init` runs this for you. Run it directly to change scope, to preview, or to remove the hook
without removing the kit.

| Flag | Meaning |
| --- | --- |
| `--host {claude,copilot}` | Host to install for; repeats. Defaults to every known host |
| `--user` | Install for every repository on this machine instead of just this one |
| `--root PATH` | Repository to install into. Defaults to the working directory |
| `--uninstall` | Remove the hook this script installs, leaving every other hook alone |
| `--interpreter CMD` | Command that runs the hook script, for a consumer without uv |
| `--dry-run` | Report what would be written and write nothing |

**A user-scope hook answers only for a repository that opted in.** The resolver reads the map
beside the vendored kit only when that kit sits inside the project being resolved, so a kit
installed in one repository never rewrites a spawn in another.

**A project-scope install refuses a `--root` the kit does not sit inside**, because the hook
command it would write names the script through `${CLAUDE_PROJECT_DIR}` and no
project-relative path can reach outside the project. The refusal names both remedies: install
with `--user`, or vendor the kit into that repository first.

### Which hosts it reaches

| Host | State |
| --- | --- |
| Claude | wired and measured. A declared tier reaches a `claude -p` dispatch, an in-session background subagent, and a spawn in a repository with no basicly at all |
| Copilot | **not wired.** That host selects a subagent's model in configuration rather than through a hook, so a declared tier is projected into `.github/agents` and nothing there reads it |
| Codex | resolvable by the resolver; no spawn surface is projected to |

## `basicly-pace`

Shows how fast each usage window of the host fills, and gives one advice per host: `start`,
`steady`, `fewer`, `hold` or `finish`. It reads only numbers that the host wrote on this machine. It uses no
network and reads no credential file.

| Command | Behaviour |
| --- | --- |
| `basicly-pace` or `basicly-pace show` | Print the used percent, the burn, the percent at the reset and one advice for each host that has a source. Exit 0, also when all is `unknown` |
| `basicly-pace show --host {claude,codex}` | Print only this host |
| `basicly-pace show --json` | Print the schema `basicly.pace.v1` |
| `basicly-pace hook --host claude` | Read the hook JSON of the host on stdin and print one line for the agent when the advice changes. `codex` is the other value |
| `basicly-pace init --host claude` | Show what this user needs for the host, then write it: the hook, the status line around the own one, the skill and the kit. `--yes` writes without a question. Exit 3 when nothing was written. `codex` is the other value |
| `basicly-pace uninstall --host claude` | Remove exactly that. The settings file is then the same byte for byte |
| `basicly-pace status --host claude` | Exit 0 when the copy of this user is the same as this command. Else exit 1 with both versions and the command that repairs it |
| `basicly-pace settings` | Print each setting in use and the path of the settings file. A wrong file ends with exit 2 and names the key |
| `basicly-pace record --host claude` | Read the status line JSON of Claude Code on stdin, save the numbers and print nothing |

Codex needs no setup. Claude Code gives the numbers only to the status line, so the status line
must call `record`. The [kit README](../../.basicly/core/kit/pace/README.md) shows how, and gives
the rule for the advice, the settings and the reasons for `unknown`.

## Where a tier is declared

In a basicly repository, a subagent source declares `tier:` and the projector writes it into
both `.claude/agents/<slug>.md` and `.github/agents/<slug>.agent.md`. The Claude file also
carries the alias of that tier (`model: opus` for `high`), so a call of a shipped agent needs
no model. An agent that a person starts as the main session carries no alias. In a repository without
basicly, write `tier:` into the agent file's own frontmatter; the host ignores a key it does
not know.

**A provider model id never appears in an agent file**
([architecture D-09](../architecture/architecture.md#d-09--a-provider-model-id-never-appears-in-an-agent-file)),
because a pinned id is not portable across agent families. The alias in the Claude root is not
an id: the host resolves it to the current model of that family.

## Transition with no-comment-ratchet

The default `no-comments` policy refuses all prose in each selected code file. A repository
can select a transition policy in `basicly.toml`:

```toml
[hooks.comments]
policy = "no-comment-ratchet"
```

Unchanged legacy comments can remain. New, rewritten or duplicated prose is refused.
The hook compares full parsed spans in HEAD and the staged index. It checks multiline
edits, deletion-created docstrings, renames and initial commits. A scanner or Git failure
refuses the commit. Working files remain unchanged.

The standalone command is `basicly-comments ratchet [paths...]`. It requires Git and uses
the same pure comparison module as the managed hook. The existing vendored `check`, `fix`
and `languages` commands remain independent of Git. Remove the transition setting when
strict enforcement can apply to the whole repository.

## Commit authorship

The commit-message hook and the CI job that runs it refuse a co-author line or a `Generated with`
line that names an AI tool or its vendor, in a commit and in the text of a pull request. A human
co-author passes. The check reads only new commits. The instruction files carry the same rule under
"Authorship". To turn off both, add this to `basicly.toml` and run `basicly install`:

```toml
[hooks.ai-credit]
enabled = false
```
