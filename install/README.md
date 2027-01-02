# Install Daily Praxis

Run these commands from the [Daily Praxis](../README.md) checkout as a regular user. The [installer](../install.sh) detects macOS or Linux and selects ARM64 or x86-64 binaries. The full installer checks the Docker CLI, Compose and engine before downloading packages or preparing the vault. The check runs locally.

```bash
./install.sh
./install.sh --check
```

## Prerequisites

- Use Bash, curl, tar, gzip and either `sha256sum` or `shasum`. For scheduling, install Docker with Compose v2 and start the Docker engine. Docker Desktop on macOS and Docker Engine on Linux run the same image.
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

This builds the [scheduler image](../container/Dockerfile) locally for ARM64 or x86-64. The build uses a [restricted context](../container/Dockerfile.dockerignore). It verifies the SHA-256 digests of the Dagu and Codex archives. The check runs a disposable container offline as a non-root user. It starts no schedules. Older native Dagu installations are left alone.

### Test scheduling locally

```bash
./tests/synthetic/check-dagu.sh
```

The [test](../tests/synthetic/check-dagu.sh) runs in the offline example container with only the sample workflow and role mounted read-only. It checks that the scheduler honors a timezone override. A temporary Dagu home contains one missed slot with a 12-hour catch-up window. The check requires both a marker and a successful run in history. Then it runs a failing job and checks the exit code and history. The container is removed on exit.

**Before scheduling real work**, choose the timezone for the schedule. Containers do not automatically inherit the host timezone. The example defaults to `America/Los_Angeles`, so an 08:00 job follows Pacific time across daylight saving changes. Set `TZ` to an IANA name such as `Europe/Berlin` in the shell or in `local/.env` before starting Compose from `local/`. Keep any explicit Dagu `tz` setting consistent and recreate existing containers after a change.

Set a catch-up policy for each workflow. Dagu 2.32.2 generates a base configuration with six hours of catch-up. Set `catchup_window: ""` to disable inherited replay.

### Connect a private deployment

Use `local/` at the root of the checkout for your private deployment. The [public example](../examples/local/) mirrors its layout with a Compose file, a preparation script, a workflow in `dags/` and a role in `roles/`. It uses no credentials, network access or model calls.

From the repository root, validate the example and run it once to print the sample role.

```bash
./examples/local/prepare.sh
docker compose -f examples/local/compose.yaml run --rm -T --user "$(id -u):$(id -g)" scheduler
```

To start a new private deployment, copy the example once. The following command stops if `local/` already exists. Keep existing private files in place.

```bash
(umask 077 && mkdir local && cp -R examples/local/. local/)
```

Replace the sample files in `local/` with your own. Keep credentials out of `examples/`. The repository ignores all of `/local/`, and the image build uses only `container/`. Git ignore rules prevent accidental staging. They provide no encryption or backup. Protect private files separately and avoid `git clean -fdx`, which can delete ignored files.

Use one scheduler for the same queues on macOS and Linux. Docker must be running and the machine awake. Before switching hosts, verify access from the container, stop the old scheduler, then transfer the checkpoints and corresponding drafts.

- Run as the owner of the mounted files with an explicit home. Mount trusted workflow definitions read-only. Give the scheduler its own writable directory for history and checkpoints. Expose only the intended output folder.
- Provide only the selected client’s credentials at runtime. Use a dedicated private CLI home for logins that rotate tokens. Mount reader credentials as individual files or in a dedicated read-only directory. Keep secrets out of build arguments, images, prompts and logs. Never mount a whole personal home or the Docker socket.
- Preserve required workspace policies, hooks and provider routing. A desktop keychain or a gateway at host localhost is unavailable inside a normal Linux container. Use your organization’s supported Linux configuration. Verify authentication and a read-only request before enabling schedules.

Codex uses Bubblewrap for sandboxed shell execution. A restricted Docker engine may deny nested user namespaces even when the app-server starts. Check the exact operations your deployment needs before enabling them. Keep shell execution off if the sandbox is unavailable.

The image includes the Codex CLI. Claude-Mem is a separate workstation component. Adding another CLI requires its own login, policy and invocation checks. Dagu has its [own license](https://github.com/dagucloud/dagu/blob/v2.32.2/LICENSING.md). Check third-party licenses before distributing an image.

## Versions and checks

| Component | Pinned or tested version | How to reproduce |
| --- | --- | --- |
| [Obsidian Desktop](install-obsidian.sh) | 1.16.2 | macOS checks the bundle ID, signature and Gatekeeper assessment. Linux verifies the downloaded AppImage by digest. |
| Node.js | 26.7.0 | Reuse a version with built-in SQLite and TypeScript support. The fallback uses Homebrew on macOS and a private binary on Linux. |
| [Claude-Mem](install-claude-mem.sh) | 18.4.0 at [790093ff](https://github.com/thedotmack/claude-mem/tree/790093ff8449a213253d6579cb4063cf0d5ddfbf) | Verify the source archive and install the bundled plugin dependencies with the frozen lockfile and lifecycle scripts disabled. |
| Bun | 1.5.0 | Verify the npm archive and keep the binary private to the bundle. No shell configuration changes. |
| [Dagu CLI](install-dagu.sh) | [2.32.2](https://github.com/dagucloud/dagu/releases/tag/v2.32.2) for Linux ARM64 and x86-64 | Verify the release archive during the build and check the version offline. |
| [Codex CLI](../container/Dockerfile) | 0.180.0 | Verify the release archive during the build and check the version offline. |

The Claude-Mem bundle lives in `~/.local/share/agent-workspace/claude-mem-790093ff8449a213253d6579cb4063cf0d5ddfbf/`. It contains `bin/bun`, the reviewed source and the plugin under `source/plugin/`. Rerunning the installer checks the existing version. A failed check leaves the existing installation in place.

**Live capture stays off.** The checks use generated text, a stub worker and in-memory SQLite. The stock filter accepts unrelated directories by default. The final filter diagnostic confirms that limitation. The installers do not connect Claude Code or Codex, read conversations, start a worker, schedule a job, download model weights or invoke inference. Any future capture requires separate approval and checks that only authorized sessions can reach storage or a model.
