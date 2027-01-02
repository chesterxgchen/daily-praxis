# Install Daily Praxis

Run these commands from the [Daily Praxis](../README.md) checkout as a regular user. The [installer](../install.sh) detects macOS or Linux and selects ARM64 or x86-64 binaries. The full installer checks the Docker CLI, Compose and engine before downloading packages or preparing the vault. The check runs locally.

```bash
./install.sh
./install.sh --check
```

## Prerequisites

- Use Bash, curl, tar, gzip and either `sha256sum` or `shasum`. For scheduling, install Docker with Compose v2 and start the Docker engine. Docker Desktop on macOS and Docker Engine on Linux run the same images.
- On macOS, install [Homebrew](https://brew.sh) if Obsidian or Node.js is missing.
- On Linux, use a recent glibc distribution with libstdc++ and libatomic. On Debian and Ubuntu the latter package is `libatomic1`. A working Node.js with built-in SQLite and TypeScript support is reused. Otherwise the installer puts a verified Node.js binary inside the private Claude-Mem bundle.
- On a Linux desktop, launching the Obsidian AppImage requires a graphical session and AppImage support, including FUSE. The installer reuses an executable `obsidian` on PATH or at `~/.local/bin/obsidian`, including symlinks. The pinned digest applies only to a new AppImage download.

## Desktop and server setup

On macOS or Linux with a display, the default includes Obsidian Desktop. Linux sessions without `DISPLAY` or `WAYLAND_DISPLAY` get the same local vault without downloading the app. Override detection with `--headless` or `--desktop`. Use the same mode for verification if the display environment changes.

```bash
./install.sh --headless
./install.sh --headless --check
```

Install one component with `./install/install-obsidian.sh`, `./install/install-claude-mem.sh` or `./install/install-dagu.sh`. Each supports `--check`. The Obsidian installer also takes the desktop mode options. Checks report missing files without installing them.

Follow [Obsidian tips](../docs/obsidian-tips.md) to open `~/Knowledge/Personal`, check privacy settings and duplicate the example board. On a server the Markdown and Canvas files remain available directly. Installation leaves existing notes and app preferences intact.

## Optional skills for Codex and Claude Code

The main installer leaves agent skills and client instructions alone. To add Task Board and No-BS Brief, run the separate [skills installer](install-skills.sh). It copies the skills into both clients’ user folders and preserves existing customizations.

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

The [Dockerfile](../container/Dockerfile) builds a shared scheduler and two single-client images for Linux ARM64 or x86-64. With no target, the installer builds all three. To build a subset, append `scheduler`, `codex` or `claude` to both commands. Either client includes the scheduler base. The Codex image retains `daily-praxis:local` as an alias for existing deployments.

The [build context](../container/Dockerfile.dockerignore) allows only the shared launcher and credential reader alongside the Dockerfile. The build verifies the SHA-256 digests of all three downloads. The check runs offline as a non-root user and verifies the expected client is present and the other is absent. It starts no schedules. Older native Dagu installations are left alone.

### Test scheduling locally

```bash
./tests/synthetic/check-dagu.sh
```

The [test](../tests/synthetic/check-dagu.sh) runs in the offline example container with the sample workflow and role directories mounted read-only. It checks that the scheduler honors a timezone override. A temporary Dagu home contains one missed slot with a 12-hour catch-up window. The check requires both a marker and a successful run in history. Then it runs a failing job and checks the exit code and history. The container is removed on exit.

**Before scheduling real work**, choose the timezone for the schedule. Containers do not automatically inherit the host timezone. The example defaults to `America/Los_Angeles`, so an 08:00 job follows Pacific time across daylight saving changes. Set `TZ` to an IANA name such as `Europe/Berlin` in the shell or in the agent folder’s `.env` before starting Compose. Keep any explicit Dagu `tz` setting consistent and recreate existing containers after a change.

Set a catch-up policy for each workflow. Dagu 2.32.2 generates a base configuration with six hours of catch-up. Set `catchup_window: ""` to disable inherited replay.

### Connect a private deployment

The [public example](../examples/local/) runs offline with the scheduler image. Validate the workflow and print its sample role once.

```bash
./examples/local/prepare.sh
docker compose -f examples/local/compose.yaml run --rm -T --user "$(id -u):$(id -g)" scheduler
```

Follow [Run an agent in Docker](../docs/agent-containers.md) to create a private copy, select one client and test its credential reader. If you already have a private deployment, follow the [upgrade steps](../docs/agent-containers.md#rotate-or-change-a-credential) to enable rotation. Keep one scheduler per queue. Before moving a queue, stop its existing scheduler and transfer its checkpoints and drafts. Docker must be running and the host awake.

The repository ignores `/local/`. Protect private files separately and avoid `git clean -fdx`, which can delete ignored files. Preserve required workspace policies, hooks and provider routing in your private deployment. The public example assumes direct API access. Codex uses Bubblewrap for sandboxed shell execution. The launcher keeps shell tools disabled, including on engines that deny nested user namespaces.

Claude-Mem remains a separate workstation component. Review [Dagu’s license](https://github.com/dagucloud/dagu/blob/v2.32.2/LICENSING.md) and the client licenses before distributing an image.

## Versions and checks

| Component | Pinned or tested version | How to reproduce |
| --- | --- | --- |
| [Obsidian Desktop](install-obsidian.sh) | 1.16.2 | macOS checks the bundle ID, signature and Gatekeeper assessment. Linux verifies the downloaded AppImage by digest. |
| Node.js | 26.7.0 | Reuse a version with built-in SQLite and TypeScript support. The fallback uses Homebrew on macOS and a private binary on Linux. |
| [Claude-Mem](install-claude-mem.sh) | 18.4.0 at [790093ff](https://github.com/thedotmack/claude-mem/tree/790093ff8449a213253d6579cb4063cf0d5ddfbf) | Verify the source archive and install the bundled plugin dependencies with the frozen lockfile and lifecycle scripts disabled. |
| Bun | 1.5.0 | Verify the npm archive and keep the binary private to the bundle. No shell configuration changes. |
| [Dagu CLI](install-dagu.sh) | [2.32.2](https://github.com/dagucloud/dagu/releases/tag/v2.32.2) for Linux ARM64 and x86-64 | Verify the release archive during the build and check the version offline. |
| [Codex CLI](../container/Dockerfile) | 0.180.0 | Verify the release archive during the build and check the version offline. |
| [Claude Code](https://downloads.claude.ai/claude-code-releases/2.1.358/manifest.json) | 2.1.358 | Verify the native Linux binary against the published checksum and check the version offline. |

The Claude-Mem bundle lives in `~/.local/share/agent-workspace/claude-mem-790093ff8449a213253d6579cb4063cf0d5ddfbf/`. It contains `bin/bun`, the reviewed source and the plugin under `source/plugin/`. Rerunning the installer checks the existing version. A failed check leaves the existing installation in place.

**Live capture stays off.** The checks use generated text, a stub worker and in-memory SQLite. The stock filter accepts unrelated directories by default. The final filter diagnostic confirms that limitation. The installers do not connect Claude Code or Codex, read conversations, start a worker, schedule a job, download model weights or invoke inference. Any future capture requires separate approval and checks that only authorized sessions can reach storage or a model.
