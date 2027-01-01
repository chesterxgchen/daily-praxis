# Install Daily Praxis tools on an Apple Silicon Mac

Run these commands as your regular Mac user from the [Daily Praxis](../README.md) checkout. Install [Homebrew](https://brew.sh) first if you need Obsidian or Node.js. The full installation downloads software from GitHub and the npm registry. Homebrew needs network access when it installs an app or package.

For a manual whiteboard, run only `./install/install-obsidian.sh` from the repository root. For the [scheduler alone](#set-up-the-local-scheduler), run `./install/install-dagu.sh`. The full installer prepares Obsidian, Claude-Mem and Dagu and runs the [Claude-Mem synthetic checks](../tests/synthetic/README.md).

```bash
./install/install-macos.sh
```

To check an existing installation without installing anything, run `./install/install-macos.sh --check`. All three component scripts also accept `--check`.

## Open the first board

Press **⌘ Space**, type **Obsidian**, then press **Return**. In Terminal, you can also run `open -a Obsidian`.

Follow [Obsidian tips for Mac](../docs/obsidian-tips.md) to open `~/Knowledge/Personal` as a vault, turn off Sync and Publish, check Restricted mode and duplicate `Boards/example-task.canvas`. The installer leaves existing boards and Obsidian preferences alone.

## Optional skills for Codex and Claude Code

The macOS installer leaves agent skills and client instructions alone. To add Task Board and No-BS Brief, run the separate [skills installer](install-skills.sh). It copies the skills into both clients’ user folders and preserves existing customizations.

```bash
./install/install-skills.sh
./install/install-skills.sh --check
```

See the [skills guide](../docs/skills.md) for single-client installation, custom vault paths and first-use examples.

## Set up the local scheduler

If Obsidian and Claude-Mem are already installed, run only the [Dagu installer](install-dagu.sh).

```bash
./install/install-dagu.sh
./install/install-dagu.sh --check
```

The script downloads the official Apple Silicon release and installs just the CLI at `~/.local/bin/dagu`. It checks the archive and executable against pinned SHA-256 digests, verifies the macOS code signature for integrity and checks the version. It leaves shell settings unchanged. If `dagu` resolves to a different copy, use `"$HOME/.local/bin/dagu" version`.

Rerunning verifies the existing binary. A different binary or a symlink at the destination stops installation without replacing it. The installer creates no service, account, schedule or workflow and leaves existing Dagu configuration alone. The optional sandbox VM and desktop app are separate.

### Test scheduling locally

Run the [scheduler test](../tests/synthetic/check-dagu.sh) separately when you want to exercise the scheduler. It needs permission to create a local Unix socket.

```bash
./tests/synthetic/check-dagu.sh
```

The test starts Dagu in a temporary home with one synthetic daily slot eight hours in the past and a 12-hour catch-up window. It checks that a local command produces a marker and a successful run history. It stops the scheduler, verifies that a deliberately failing command returns an error and records a failure, then removes the test data. The test uses no personal workflows, agents or model calls.

**Before scheduling real work**, choose a catch-up policy for each workflow. Dagu 2.32.2 generates a base configuration with six hours of catch-up. A new schedule can run immediately for a past slot. Set `catchup_window: ""` to disable inherited catch-up when replay would be unsafe. The test’s 12-hour window applies only to the fixture.

Dagu runs as a separate program under its [own license](https://github.com/dagucloud/dagu/blob/v2.32.2/LICENSING.md). The repository contains no Dagu binaries or personal agent definitions.

## Installation record

| Component | Verified on 1 January 2027 | How to reproduce |
| --- | --- | --- |
| [Obsidian Desktop](install-obsidian.sh) | 1.16.2, macOS 26.7.1 arm64 | Reuse the app in Applications or install the current Homebrew cask. Check the bundle identifier, signature and Gatekeeper assessment. |
| Node.js | 26.7.0 already installed | Reuse a version with built-in SQLite and TypeScript support. Install the Homebrew formula if absent. |
| [Claude-Mem](install-claude-mem.sh) | 18.4.0 at [790093ff](https://github.com/thedotmack/claude-mem/tree/790093ff8449a213253d6579cb4063cf0d5ddfbf) | Verify the source archive and install the bundled plugin dependencies with the frozen lockfile and lifecycle scripts disabled. |
| Bun | 1.5.0 for macOS arm64 | Verify the npm archive and keep the binary private to the bundle. No shell configuration changes. |
| [Dagu CLI](install-dagu.sh) | [2.32.2](https://github.com/dagucloud/dagu/releases/tag/v2.32.2) for macOS arm64 | Verify the pinned release and executable, then run the optional scheduler test in isolation. |

The Claude-Mem bundle lives in `~/.local/share/agent-workspace/claude-mem-790093ff8449a213253d6579cb4063cf0d5ddfbf/`. It contains `bin/bun`, the reviewed source and the plugin under `source/plugin/`. Rerunning the installer checks the existing version. A failed check leaves the existing installation in place.

**Live capture stays off.** The checks use generated text, a stub worker and in-memory SQLite. The stock filter accepts unrelated directories by default. The final filter diagnostic confirms that limitation. The installers do not connect Claude Code or Codex, read conversations, start a worker, schedule a job, download model weights or invoke inference. Any future capture requires separate approval and checks that only authorized sessions can reach storage or a model.
