# Daily Praxis · 知行日新

**Learn to work better with AI agents every day.**

The goal is to give agents enough context and authority to carry work forward while you’re away, then review the results together. Each review should make the next task easier to start, easier to check, or less likely to repeat a mistake.

Suppose an agent compares two drafts and concludes that a missing option was rejected. You find no record of that decision. Together you add one question to the review checklist — *What evidence shows the decision changed?* The test comes on the next comparison. Can the agent spot the uncertainty without a reminder?

## Why the name

[**Praxis**](https://www.etymonline.com/word/praxis) comes from the Greek **πρᾶξις**, meaning action or doing. **Daily** makes it a habit. Put an idea into practice, look at what happened, and use what you learned tomorrow.

We chose the Chinese name **知行日新** by combining two ideas.

- **知行** evokes [Wang Yangming’s 知行合一](https://plato.stanford.edu/entries/wang-yangming/), the unity of knowing and acting.
- **日新** means daily renewal. [*The Great Learning* (《礼记·大学》)](https://hudong.moe.gov.cn/jyb_xwfb/moe_2082/2025/2025_zl02/202508/t20250819_1402068.html) records the inscription “苟日新，日日新，又日新。” Renew yourself today, then do it again each day.

## What goes where

| Location | Contents |
| --- | --- |
| This repository | Reusable setup scripts, documentation, a fictional [example board](examples/example-task.canvas) and [synthetic checks](tests/synthetic/README.md) |
| Knowledge Workspace at `~/Knowledge/Personal/` | Your private Obsidian vault with working boards, daily notes, decisions, evidence and lessons |
| `~/.local/share/agent-workspace/` | The local Claude-Mem software bundle and its dependencies |
| `~/.local/bin/dagu` | The standalone scheduler executable |

Keep the vault outside the checkout. The installer copies the example into the vault once if it’s missing. Edit that copy in Obsidian. The installer leaves your edits in place and never copies anything back into Git.

**Sharing the code and sharing knowledge are separate decisions.** Keep real conversations, credentials, memory databases and personal notes out of Git. If a lesson could help the team, review what to share and approve it separately.

## Six practices

Inspired by [Dewei Zhai’s account of working with agents](https://lnkd.in/p/gWwR-Adt), these practices guide the project.

1. **Start with a board.** Map the question, evidence and options. Link decisions to their reasons.
2. **Ask for a brief.** Get the evidence, a recommendation, the strongest alternative, uncertainty and the cost of waiting. Record your decision separately.
3. **Give each conversation an owner.** One agent follows up with each colleague across threads and projects. Sending a message requires permission.
4. **Check locally.** Run routine checks on a schedule and wake an agent only when a change calls for judgment.
5. **See the work on one page.** Show each assignment, its agent, sessions, waiting state and next action.
6. **Review together.** Pick one lesson each day and check whether it improves the next comparable task.

## Try the first practice

The installer prepares a local workspace on Apple Silicon Macs. You can start with Obsidian alone. See the [setup guide](install/README.md) for prerequisites, the optional Claude-Mem bundle, the Dagu scheduler and installation checks.

```bash
./install/install-obsidian.sh
```

Follow [Obsidian tips for Mac](docs/obsidian-tips.md) to launch the app, check privacy settings and duplicate the example board for a real task.

Before you start, write down the question and the evidence. Afterward, record what you decided and why. Reopen the board tomorrow and see if you can resume without rereading the chat.

## Optional bootstrap skills

[Task Board](skills/task-board/SKILL.md) helps an agent resume the same Obsidian board across sessions. [No-BS Brief](skills/no-bs-brief/SKILL.md) turns the evidence into a recommendation and keeps your decision separate.

```bash
./install/install-skills.sh
./install/install-skills.sh --check
```

This installs both skills for Codex and Claude Code. See the [skills guide](docs/skills.md) to select one client, choose another vault or try a worked example. Existing skill directories stay intact.

## Prepare the local scheduler

The [Dagu setup guide](install/README.md#set-up-the-local-scheduler) covers installation, version checks and an optional test using a disposable workflow.

```bash
./install/install-dagu.sh
./install/install-dagu.sh --check
```

**Current scope** — You can maintain boards manually or with an agent you invoke. The installers start no services or agents and create no schedules. Live capture, automatic notes and team sharing remain off.

## License

Daily Praxis uses the [Apache License, Version 2.0](LICENSE), except for [No-BS Brief](skills/no-bs-brief/SKILL.md), which retains its [MIT license](skills/no-bs-brief/LICENSE). Third-party software installed by the setup scripts remains subject to its own licenses.
