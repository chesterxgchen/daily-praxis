# Daily Praxis · 知行日新

**Learn to work better with AI agents every day.**

The goal is to give agents enough context and authority to carry work forward while you’re away. That includes looking back at their own work, finding mistakes and checking whether their corrections helped.

Suppose an agent compares two drafts and concludes that a missing option was rejected. Later, it checks the decision record and finds no evidence for that conclusion. It proposes a question for future comparisons — *What evidence shows the decision changed?* After the next comparison, it checks whether that question caught the same mistake.

## Why the name

[**Praxis**](https://www.etymonline.com/word/praxis) comes from the Greek **πρᾶξις**, meaning action or doing. **Daily** makes it a habit. Put an idea into practice, look at what happened, and use what you learned tomorrow.

We chose the Chinese name **知行日新** by combining two ideas.

- **知行** evokes [Wang Yangming’s 知行合一](https://plato.stanford.edu/entries/wang-yangming/), the unity of knowing and acting.
- **日新** means daily renewal. [*The Great Learning* (《礼记·大学》)](https://hudong.moe.gov.cn/jyb_xwfb/moe_2082/2025/2025_zl02/202508/t20250819_1402068.html) records the inscription “苟日新，日日新，又日新。” Renew yourself today, then do it again each day.

## What goes where

| Location | Contents |
| --- | --- |
| Tracked files | Reusable setup scripts, documentation, a fictional [example board](examples/example-task.canvas) and [synthetic checks](tests/synthetic/README.md) |
| `local/` | Private scripts, role instructions, schedules and settings. This repository ignores the directory. See the [agent layout](examples/local/) and [private settings example](examples/private-settings/README.md). |
| Knowledge Workspace at `~/Knowledge/Personal/` | Your private Obsidian vault with working boards, daily notes, decisions, evidence and lessons |
| `~/.local/share/agent-workspace/` | The local Claude-Mem software bundle and its dependencies |
| [Read-only connectors](connectors/README.md) | Collect GitHub issues, pull requests or Jira Cloud tickets into a private snapshot. Keep source credentials in the collector. |
| Docker images | A common Dagu scheduler and separate [Codex and Claude Code images](docs/agent-containers.md) |

Keep the vault outside the checkout. The installer copies the example into the vault once if it’s missing. Edit that copy in Obsidian. The installer leaves your edits in place and never copies anything back into Git.

**Sharing the code and sharing knowledge are separate decisions.** Keep real conversations, credentials, memory databases and personal notes out of Git. If a lesson could help the team, review what to share and approve it separately.

You can version deployment code in an independent private repository under `local/`. The parent ignore rule stops at that boundary. Give the private repository its own file allowlist and secret scans. Try the [offline routing example](examples/private-settings/README.md) before adding any real rules.

Coding agents should follow [AGENTS.md](AGENTS.md). [CLAUDE.md](CLAUDE.md) imports the same instructions for Claude Code. Scheduled workers use the role selected by their workflow.

## Six practices

These practices draw on [Dewei Zhai’s account of working with agents](https://lnkd.in/p/gWwR-Adt). They guide the project as it develops.

1. **Have the agent open a board first.** For each new task, the agent maps the steps and the reasons behind them as it works. Put reusable findings on linked cards to build a knowledge graph. Have the agent turn recurring workflows into templates.
2. **Teach the agent how to brief you.** Define what a progress report or request for guidance should cover and how to present it. Ask for evidence, a recommendation and what remains uncertain. Record your decisions and reasons so the agent can turn recurring patterns into a decision skill.
3. **Give a persistent agent responsibility for asynchronous communication.** It handles the whole exchange, avoids duplicate questions and routes replies back to the requesting agents. They can keep working while they wait.
4. **Schedule local checks and wake agents selectively.** Let scripts do the routine polling and record failures. Call the model only when a result needs judgment.
5. **See every session in one window.** Give each session a row showing its status. Open the one that needs you, make a decision and return to the same overview.
6. **AI retrospectives, AI retrospectives, and more AI retrospectives.** AI can only revisit what was recorded. That’s why practice 1 matters. The agent repeatedly examines the whiteboards, decisions and knowledge cards, looks for problems and checks whether earlier changes helped.

   For example, Dewei put the decision skill from practice 2 into **shadow mode**. Each night the agent independently replayed the day’s decisions without acting, then compared its choices with his. He examined each disagreement. Sometimes he could have made a better decision. Sometimes the skill needed work. He made changes and repeated the process.

**Daily Praxis permission rule** — An agent needs authorization to send a message. It identifies itself when it writes on your behalf.

Try the [work overview](overview/README.md) to inspect a session, trace a failed check and record a private draft decision. The standalone demo uses fictional records.

## Install

Run the same commands on macOS and Linux. The [installer](install.sh) detects the operating system and CPU. It checks Docker, builds the scheduler and agent images and sets up a local vault and Claude-Mem. Install Docker with Compose v2 first. On a Linux server without a display, it skips Obsidian Desktop.

```bash
./install.sh
./install.sh --check
```

See the [setup guide](install/README.md) for prerequisites and desktop options. The installer leaves services and schedules alone.

## Try the first practice

For just the vault and Obsidian, run this instead of the full installation.

```bash
./install/install-obsidian.sh
```

Follow [Obsidian tips](docs/obsidian-tips.md) to launch the app, check privacy settings and duplicate the example board for a real task.

Ask the agent to open the board before it starts and update it as it works. If you’re trying the exercise by hand, map the question, evidence and decisions yourself. Reopen the board tomorrow and see if you can explain what changed and why without rereading the chat.

## Optional bootstrap skills

[Task Board](skills/task-board/SKILL.md) helps an agent resume the same Obsidian board across sessions. [No-BS Brief](skills/no-bs-brief/SKILL.md) turns the evidence into a recommendation and keeps your decision separate.

```bash
./install/install-skills.sh
./install/install-skills.sh --check
```

This installs both skills for Codex and Claude Code. See the [skills guide](docs/skills.md) to select one client, choose another vault or try a worked example. Existing skill directories stay intact.

## Prepare the local scheduler

To try Dagu without installing either agent, build the shared scheduler image and run the offline test.

```bash
./install/install-dagu.sh scheduler
./tests/synthetic/check-dagu.sh
```

**One client per agent.** The [Dockerfile](container/Dockerfile) adds Codex or Claude Code to the same scheduler base. Each agent keeps its workflows and history under `local/`. An offline reader supplies the current credential before each CLI launch. Several agents can use the same image. See the [agent setup guide](docs/agent-containers.md) for a two-agent example.

Try the [workflow example](workflow/README.md) to record a baseline, detect new or changed items and prepare private drafts within a daily call budget.

**Current scope** — You can maintain boards manually or with an agent you invoke. The installers start no services or agents and create no schedules. Live capture, automatic notes and team sharing remain off.

## License

Daily Praxis uses the [Apache License, Version 2.0](LICENSE), except for [No-BS Brief](skills/no-bs-brief/SKILL.md), which retains its [MIT license](skills/no-bs-brief/LICENSE). Third-party software installed by the setup scripts remains subject to its own licenses.
