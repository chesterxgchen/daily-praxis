# Run an agent in Docker

**Pick one client for each agent.** An image contains software. A running container adds a specific role, schedule, credential and history. Two reviewers can share the Codex image while keeping their work separate.

```text
daily-praxis:scheduler       Dagu, Python, GitHub CLI
├── daily-praxis:codex       + Codex       → reviewer container
└── daily-praxis:claude      + Claude Code → writer container
```

The [Dockerfile](../container/Dockerfile) builds both targets from the same base. Each worker runs Dagu for its own workflows. A step calls [praxis-agent](../container/agent_plugins.py) only when it needs a model. The command reads one prompt from standard input, prints the final answer and exits. It fails if it finds zero or multiple supported CLIs.

## Try it offline

From the checkout, build the images and run the synthetic two-agent test. It uses disposable credentials and fake clients for the workflows. A separate check runs the installed Codex CLI against a local mock provider and verifies the outgoing login headers. The containers have no external network access.

```bash
./install/install-dagu.sh
./tests/synthetic/check-agents.sh
```

For just one client, run `./install/install-dagu.sh codex` or `./install/install-dagu.sh claude`. For the scheduler alone, see the [offline example](../install/README.md#connect-a-private-deployment).

## Create private agents

Use these commands once, from the checkout. Each copy gets a separate Compose project named after its folder. Choose unique lowercase folder names on the Docker host. The commands stop if a destination already exists.

```bash
(
  set -eu
  umask 077
  mkdir -p local
  for name in reviewer writer; do
    mkdir "local/$name"
    cp examples/local/compose.yaml examples/local/compose.agent.yaml examples/local/praxis "local/$name/"
    cp -R examples/local/dags examples/local/roles "local/$name/"
    mkdir "local/$name/secrets"
  done
  echo codex >local/reviewer/client
  echo claude >local/writer/client
)
```

The sample roles are placeholders. Edit the files in each private copy. Assign each queue to only one agent.

| In each agent folder | Purpose |
| --- | --- |
| `client` | One line containing `codex` or `claude` |
| `dags/` and `roles/` | Trusted workflows and instructions, mounted read-only |
| `secrets/codex.key` or `secrets/claude.key` | Default single-line OpenAI or Anthropic API key |
| `secrets/credential` | Optional selection of a different source file, described below |
| `state/` | Private Dagu history, logs and outputs, preserved on restart |
| `.env` | Optional timezone setting such as `TZ=Europe/Berlin`. The default is Pacific time. |

## Choose a credential

For an API key, have your secret manager write the default key file above. No further configuration is needed.

**Keep the credential in a dedicated directory.** The offline reader mounts that directory read-only. Use the agent’s `secrets/` directory or a separate directory containing only the selected credential. The deployment user must own the directory (mode `0700`) and file (mode `0600`). Use a regular file without symbolic or hard links.

- Keep credentials outside `state/`, `roles/` and `dags/`. The worker can read all three and write to `state/`. The launcher checks the source’s parent directories by filesystem identity, including aliases.
- Never use your home directory, a CLI home such as `~/.codex` or `~/.claude`, or a directory of unrelated secrets. If your host CLI stores its login alongside other files, use a credential manager that renews a dedicated file or use a separate API key. A one-time copy will go stale.
- Keep secrets out of Git, images, command arguments and `.env`.

To use an existing host file instead, write the credential type and absolute file path on separate lines in `secrets/credential`. For Codex sign-in, add the expected account ID on line three. The launcher reads literal lines. It never evaluates shell expressions in that file.

| Type | Host file |
| --- | --- |
| `codex-key`, `claude-key` | One API key for the selected client |
| `codex-login` | Codex `auth.json` with a ChatGPT sign-in. Use its `tokens.account_id` as the expected account ID. |
| `claude-login` | Claude Code `.credentials.json` containing `claudeAiOauth.accessToken` and `expiresAt` in epoch milliseconds |
| `claude-oauth` | One token for `CLAUDE_CODE_OAUTH_TOKEN` |
| `claude-bearer` | One token for `ANTHROPIC_AUTH_TOKEN` |

If your shell already points to a Claude token file in a dedicated directory, use the same file for the writer. The command records its path. The reader opens it again for every request.

```bash
(
  umask 077
  printf '%s\n' claude-oauth "${CLAUDE_CODE_OAUTH_TOKEN_FILE:?Set the token file path first}" >local/writer/secrets/credential
)
```

For a Codex reviewer, have your credential manager maintain the login at `local/reviewer/secrets/auth.json`. Confirm the intended account first. This example uses `jq` to record only its ID along with the type and path.

```bash
(
  set -eu
  umask 077
  login="$PWD/local/reviewer/secrets/auth.json"
  account=$(jq -er '.tokens.account_id' "$login")
  printf '%s\n' codex-login "$login" "$account" >local/reviewer/secrets/credential
)
```

Each agent has a separate [credential reader](../container/praxis_credentials.py) running the scheduler image with networking disabled. It opens the selected filename on every request and refuses links, including links installed during rotation. The worker receives a key, token or temporary login over a private Unix socket. Codex gets an account ID, access token and ID token in a temporary `auth.json`. Claude gets one credential environment variable. Refresh tokens stay with the reader. For Codex, the launcher sets `last_refresh` to the current UTC time on the temporary copy so the CLI sends the access token. The host still owns renewal and the reader checks the access token’s original expiry.

Before writing a successful answer to stdout, the launcher replaces exact occurrences of the key or login values used for that request with `[REDACTED]`. This also protects Dagu’s captured output if the host rotates the file during the call. Encoded or partial values can still appear. Keep workflow logs private.

The launcher removes its temporary directory on return. A separate cleanup process watches a pipe from the launcher so it can remove the same directory if a workflow timeout kills the whole step. Interrupting `praxis ask` also triggers cleanup of its temporary Docker project. This can take a few seconds while Docker releases the socket volume.

Trust every workflow in a worker because it can request that worker’s access material. The [Compose override](../examples/local/compose.agent.yaml) enables outbound access for the worker. The example uses direct provider APIs. For managed accounts, use an approved private integration that preserves required sign-in, routing, hooks and policies. Never mount your desktop home or the Docker socket.

## Check, then run

From the checkout, validate the credential and workflows without contacting a provider. Both `check` and `ask` use a temporary reader so they leave a running scheduler alone.

```bash
./local/reviewer/praxis check
./local/writer/praxis check
```

The next command sends a synthetic prompt to the reviewer’s provider. It can incur charges.

```bash
printf '%s\n' 'Reply with the word ready.' | ./local/reviewer/praxis ask --timeout 60
```

To call the same client from Dagu, add a step to a private workflow with `working_dir: ..`. This example reads a role file and sends its contents to the provider. Dagu can retain the answer in its logs.

`praxis ask` and `praxis-agent` accept `--timeout` in positive whole seconds. The default is **155 seconds** per client invocation. A timeout stops the local client. The provider may still charge for work already done.

Set Dagu’s `timeout_sec` longer than the client limit so the workflow has time for startup, other steps and cleanup. Raising `timeout_sec` alone leaves the client limit unchanged. Here the client has five minutes and the workflow has six.

```yaml
working_dir: ..
timeout_sec: 360
steps:
  - id: draft
    run: praxis-agent --timeout 300 < roles/example.md
```

The example has no schedule. Add one only when the role, data access and budget are ready. Use the [scheduler guide](../install/README.md#test-scheduling-locally) to decide whether missed runs should be replayed. Start, inspect and stop each agent independently.

```bash
./local/reviewer/praxis start
./local/reviewer/praxis status
./local/reviewer/praxis stop
```

## Rotate or change a credential

**The host owns renewal.** Have your credential manager replace the file atomically at the same path, keeping the owner and permissions. Keep the directory in place. The reader picks up the new file on the next request without restarting the reader or scheduler.

- The reader rejects a changed Codex account and file-backed logins expiring within 60 seconds. Only the provider can confirm whether an opaque key or token is still valid.
- If the new file is missing, invalid or unreadable, the request fails. Restore the source, run `./praxis check` and restart the agent if its reader is unavailable.
- Stop the agent before switching clients, changing the source path or type, or moving the credential directory. Run `./praxis check` and `./praxis start` after the change.

**Upgrading an existing copy** — Stop the agent, rebuild the images with `./install/install-dagu.sh`, and bring the new `examples/local/praxis` and `compose.agent.yaml` into your private copy together. Preserve customizations and `state/`. Check the directory permissions and move any login source out of worker mounts and CLI homes. Rotate credentials if they were exposed to an untrusted worker or its logs. Check and start the agent. Older Compose files still support their original direct API key mount and require a restart on rotation.
