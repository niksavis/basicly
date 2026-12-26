# gitleaks

Find passwords, tokens and keys in git changes, in git history and in files. Use it before a commit or before you share a file.

## Rules

- **Add `--redact` to every command.** Without it, `-v` and every report show the secret, and the secret then goes into your log and your context.
- **Use `--staged` before a commit.** `--pre-commit` alone reads only changes that are not staged, so it passes with a staged secret.
- **Add new files to git first.** `--staged` does not see an untracked file. `gitleaks dir` does.
- **`gitleaks git` without `--staged` reads commits only.** It passes with a secret that is staged and not committed.
- **Report a finding by its file, line and rule, not by its value.** A secret in a pushed commit is known to others. Tell the person to revoke it, because a deleted line stays in the history.
- **Do not add an ignore entry to get a pass.** Ask the person when a finding looks wrong.

## Commands

```bash
gitleaks git --staged --redact --no-banner
gitleaks git --staged --redact --no-banner -v
gitleaks git --redact --no-banner
gitleaks dir . --redact --no-banner
gitleaks git --staged --redact --no-banner -f json -r -
```

## Output

- Exit code 0 means no finding. Exit code 1 means findings or an error, so read the message.
- Without `-v` or a report, it prints only the number of findings.
- `-f json -r -` prints the report to stdout for `jq`.
