# Keep deployment rules in a private repository

A team wants to suggest a reviewer for each report. The public project can show how the rule works with fictional labels and reviewers. The team's real mappings, roles and schedules belong in a private checkout. Credentials and live records stay outside both histories.

## Try it offline

Run from the public repository root with the [scheduler image](../../install/README.md) built. The container has no network, receives only this example directory and writes no files. No connector login or model is needed.

```bash
docker run --rm --pull never --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges \
  --volume "$PWD/examples/private-settings:/example:ro" \
  "${PRAXIS_IMAGE_REPOSITORY:-daily-praxis}:scheduler" \
  python3 -B /example/preview.py /example/settings.example.json /example/fixture.json
```

[preview.py](preview.py) reads [the settings](settings.example.json) and [four fictional reports](fixture.json). Each output line contains only an item ID and a suggested reviewer.

| Report | Evidence | Suggested reviewer |
| --- | --- | --- |
| 41 | Documentation label | `docs-reviewer` |
| 42 | Accessibility label | `design-reviewer` |
| 43 | Labels point to different reviewers | `triage` |
| 44 | No matching label | `triage` |

An incomplete item also goes to triage. A failed snapshot or a queue mismatch stops the preview. Run `python3 -B -m unittest discover -s examples/private-settings` to check the rules locally with Python 3.

Only this example script interprets `reviewer_by_label`. Daily Praxis does not automatically load this file. To use a rule in a private workflow, have a trusted step read a successful, current [connector snapshot](../../connectors/README.md#snapshot-and-failures) and the reviewed settings. The preview suggests a reviewer. It never assigns work or sends a message.

## What belongs in each place

| Location | What to keep |
| --- | --- |
| Public repository | Reusable tools, fictional examples and synthetic tests |
| Private repository at `local/` | Deployment code, credential-free settings templates, approved role instructions and schedules |
| Outside both histories | Actual logins, keys, tokens, `.env`, runtime settings, snapshots, generated drafts, logs, budgets, state and backups |

The parent ignores `local/`. **The private repository needs its own protections.** The [example ignore file](gitignore.example) allows only six paths. Git can still stage ignored files by force and continues tracking files it already knows. Scan the staged content and outgoing history before publishing.

## Start a new private checkout

Run only in a fresh public checkout. If `local/` already exists, leave it in place. Check its Git root and review the existing deployment separately. If you already have a private remote, clone it into an absent `local/` instead of initializing another project.

This example stops at an existing directory and verifies the new Git root before copying any files. It creates no remote, commit, credential or schedule.

```bash
(
  set -eu
  umask 077
  git check-ignore -q local/AGENTS.md
  mkdir local
  git init -q -b main local
  test "$(git -C local rev-parse --show-toplevel)" = "$(cd local && pwd -P)"
  example=examples/private-settings
  mkdir local/config local/roles
  cp "$example/gitignore.example" local/.gitignore
  cp "$example/AGENTS.example.md" local/AGENTS.md
  cp CLAUDE.md local/CLAUDE.md
  cp "$example/settings.example.json" local/config/settings.example.json
  cp "$example/preview.py" local/preview.py
  cp workflow/role.md local/roles/reviewer.md
  git -C local status --short --untracked-files=all
)
```

Codex reads the copied [AGENTS.md template](AGENTS.example.md). Claude Code imports it through the copied [CLAUDE.md](../../CLAUDE.md). The scheduled worker receives [the role](../../workflow/role.md) only when its workflow passes that file to the launcher.

## Before the first push

1. Verify that `local/` has its own Git root and its only push destination is the intended **private** project. Keep credentials out of remote URLs. Leave the parent repository's remotes unchanged.
2. Review the six paths. Add new source files to the private allowlist individually. Keep only references to [dedicated credential files](../../docs/agent-containers.md#choose-a-credential) in configuration. Never put a credential in a role or fixture.
3. From the private root, stage the reviewed paths explicitly. Inspect `git diff --cached --stat` and run `gitleaks git --staged --pre-commit --redact --no-banner .` with Gitleaks 8. Stop on any finding or scanner failure. Review the staged diff privately and sign the commit.
4. Verify the signature, scan history with `gitleaks git --redact --no-banner .` and check the destination again. Automate both scans with private Git hooks or your organization's equivalent. The example installs no hooks. Review any exposure privately and revoke or rotate affected credentials.
