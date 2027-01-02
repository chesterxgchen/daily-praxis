# Run an agent in Docker

**Pick one client for each agent.** An image contains software. A running container adds a specific role, schedule, credential and history. Two reviewers can share the Codex image while keeping their work separate.

```text
daily-praxis:scheduler       Dagu, Python, GitHub CLI
├── daily-praxis:codex       + Codex       → reviewer container
└── daily-praxis:claude      + Claude Code → writer container
```

The [Dockerfile](../container/Dockerfile) builds both targets from the same base. Each container runs Dagu for its own workflows. A step calls [praxis-agent](../container/agent_plugins.py) only when it needs a model. The command reads one prompt from standard input, prints the final answer and exits. It fails if it finds zero or multiple supported CLIs.

## Try it offline

From the checkout, build the images and run the synthetic two-agent test. It uses disposable keys, fake clients and no network during the test.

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
| `secrets/codex.key` or `secrets/claude.key` | One OpenAI or Anthropic API key, mounted read-only for the selected client |
| `state/` | Private Dagu history, logs and outputs, preserved on restart |
| `.env` | Optional timezone setting such as `TZ=Europe/Berlin`. The default is Pacific time. |

Use a secret manager to place a single-line API key in the selected file. Set its permissions to `0600` and run the launcher as the owner. Keep keys out of the shell command line, Git, images and `.env`. Treat every workflow in that container as trusted because it can read the key and the agent's state.

The [Compose override](../examples/local/compose.agent.yaml) enables outbound network access. The example uses direct provider APIs with a temporary CLI home per request. For managed accounts, use an approved private integration that preserves the required sign-in, routing, hooks and policies. Never mount your desktop home or the Docker socket.

## Check, then run

From the checkout, validate the key file and workflows. This makes no provider request.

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

Stop an agent before changing its client or rotating a key. Check the replacement and start the agent again. Its previous logs remain in its own `state/` folder.
