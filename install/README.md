# Practice 1 on an Apple Silicon Mac

Run these commands as your regular Mac user from the [Daily Praxis](../README.md) checkout. Install [Homebrew](https://brew.sh) first if you need Obsidian or Node.js. The full installation downloads software from GitHub and the npm registry. Homebrew needs network access when it installs an app or package.

For a manual whiteboard, run only `./install/install-obsidian.sh` from the repository root. To also prepare Claude-Mem and run the [synthetic checks](../tests/synthetic/README.md), use the full installer.

```bash
./install/install-macos.sh
```

To check an existing installation without installing anything, run `./install/install-macos.sh --check`. The two component scripts also accept `--check`.

## Open the first board

1. Launch Obsidian and select **Open folder as vault**. In the folder picker press **Command-Shift-G** and enter `~/Knowledge/Personal`.
2. Open **Boards → example-task.canvas**. Canvas, Backlinks and Graph view are built in. Keep Restricted Mode enabled and leave Sync and Publish off for this vault.
3. Create your own task boards in **Boards**. The **Daily** folder starts empty. The installer leaves existing board contents and Obsidian preferences alone.

## Installation record

| Component | Verified on 1 January 2027 | How to reproduce |
| --- | --- | --- |
| [Obsidian Desktop](install-obsidian.sh) | 1.16.2, macOS 26.7.1 arm64 | Reuse the app in Applications or install the current Homebrew cask. Check the bundle identifier, signature and Gatekeeper assessment. |
| Node.js | 26.7.0 already installed | Reuse a version with built-in SQLite and TypeScript support. Install the Homebrew formula if absent. |
| [Claude-Mem](install-claude-mem.sh) | 18.4.0 at [790093ff](https://github.com/thedotmack/claude-mem/tree/790093ff8449a213253d6579cb4063cf0d5ddfbf) | Verify the source archive and install the bundled plugin dependencies with the frozen lockfile and lifecycle scripts disabled. |
| Bun | 1.5.0 for macOS arm64 | Verify the npm archive and keep the binary private to the bundle. No shell configuration changes. |

The Claude-Mem bundle lives in `~/.local/share/agent-workspace/claude-mem-790093ff8449a213253d6579cb4063cf0d5ddfbf/`. It contains `bin/bun`, the reviewed source and the plugin under `source/plugin/`. Rerunning the installer checks the existing version. A failed check leaves the existing installation in place.

**Live capture stays off.** The checks use generated text, a stub worker and in-memory SQLite. The stock filter accepts unrelated directories by default. The final filter diagnostic confirms that limitation. These scripts do not connect Claude Code or Codex, read conversations, start a worker, schedule a job, download model weights or invoke inference. Any future capture requires separate approval and checks that only authorized sessions can reach storage or a model.
