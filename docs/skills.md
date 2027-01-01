# Start with a board and a brief

Use [Task Board](../skills/task-board/SKILL.md) to keep the evidence for a task in one place. Use [No-BS Brief](../skills/no-bs-brief/SKILL.md) when you need a recommendation you can act on. Either skill can work independently.

## Install

Run these commands from the Daily Praxis checkout as your regular user. The [skill installer](../install/install-skills.sh) uses Bash and local files. It does not download software, change global instructions, open the vault or start an agent. Install the clients you want to use separately.

```bash
./install/install-skills.sh
./install/install-skills.sh --check
```

The default is both clients. For just one, add `--client codex` or `--client claude` to each command. Start a fresh client session after installing.

| Client | User skill folder | Invoke Task Board | Invoke No-BS Brief |
| --- | --- | --- | --- |
| Codex | `~/.agents/skills/` | `$task-board` | `$no-bs-brief` |
| Claude Code | `~/.claude/skills/` | `/task-board` | `/no-bs-brief` |

If `CLAUDE_CONFIG_DIR` is set, the installer uses its `skills/` subfolder. These are user-level copies available across projects. Use explicit invocation when you want to be sure the client selects the skill.

## Choose where boards go

The default vault is `~/Knowledge/Personal`, created by the [Obsidian installer](../install/install-obsidian.sh). If you already have a different vault, choose it on the first install. This example configures only Codex for a vault named **Work Notes**.

```bash
./install/install-skills.sh --client codex --workspace "$HOME/Work Notes"
./install/install-skills.sh --client codex --workspace "$HOME/Work Notes" --check
```

The installer saves that absolute path in the installed `task-board/workspace.txt`. You can edit that one-line local file later or specify a different vault in a task. Keep personal work outside the checkout. The agent needs access to the selected folder, and its own data policies still apply. Only include material you can share with that agent.

## Try both skills

In Codex, try these two requests in the same conversation. For Claude Code, use the slash commands in the table instead.

> `$task-board` Start a board called “Release checklist”. The first draft listed a rollback test. The second draft omits it. We have no recorded decision about removing it. Keep the original drafts unchanged.

> `$no-bs-brief` Should we drop the rollback test? Give the evidence, your recommendation, the best alternative and the cost of waiting. Keep the choice open for me.

Open the board in Obsidian under **Boards**. The missing item is an observation. The brief should explain what is still unknown. Then try a follow-up.

> `$task-board` Update the same release checklist board. I decided to keep the rollback test because the release needs a recovery plan. We have not run the test yet.

Check that there is one board, the recommendation and your choice are distinguishable, and the test outcome is still pending.

## Rerun or update

The installer copies only the two skill entry points and the No-BS Brief license. It never rewrites an existing skill directory. If a required file differs or is missing from an existing directory, it reports the conflict and returns a nonzero exit status. Other missing skills may still be installed. Compare the files and merge any desired changes locally. Keep your own edits and examples outside the public repository.

`--check` compares the installed files with the checkout without writing anything. Include `--workspace` to check the saved path too. To exercise installation in disposable client folders, run [the installer test](../tests/synthetic/check-skills.sh) with `./tests/synthetic/check-skills.sh`.

## Attribution

Task Board uses the project’s [Apache License 2.0](../LICENSE). No-BS Brief adapts [Dewei Zhai’s original](https://github.com/zhaidewei/no-bs-brief/blob/73a144574480f19f11df16900cea686851d113d2/skills/no-bs-brief/SKILL.md) and retains the [MIT license](../skills/no-bs-brief/LICENSE).
