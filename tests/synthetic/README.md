# Rerun the isolated Claude-Mem checks

These [checks](check-source.mjs) exercise selected functions from the pinned Claude-Mem source. They use generated messages and a stub worker. They do not launch an observer, a model server or a capture job.

## What the checks cover

| Check | Observed behavior | Remaining limit |
| --- | --- | --- |
| [Claude-Mem launcher and Stop helpers](check-source.mjs) | The literal tool-hook switch blocked the configured pre-tool, post-tool and failed-tool events. A stub saw the control events, user prompt and Stop. Archive and deliverable helpers defaulted on and respected the proposed opt-outs. | A stub replaces the worker. This cannot verify every installed hook or storage destination. |
| [Transcript and storage](check-source.mjs) | The observer prompt omitted a rejection in the middle of a long message. A separate synthetic reader located its UUID, block and offset. With the archive off, both speakers still generated SQLite segment rows. Turning off segments also disabled the observer check. Deleting the session cleared its segment rows. | The reader is a fixture exercise. The SQLite test uses the original table, chunking and triggers with a Node database adapter. It does not certify erasure of a real installation. |
| Project filter | With the default empty exclusions the filter accepted the approved project, an unrelated sibling and an empty working directory. | The default filter cannot enforce permission to capture only a specific project or session. |

## Test the installers

Run `./tests/synthetic/check-install.sh` to check Docker prerequisites, headless setup, preservation of existing boards and Linux Obsidian launchers. Run `./tests/synthetic/check-skills.sh` to test the optional skill installer. Both use temporary home directories and run offline. The [Dagu scheduler check](../../install/README.md#test-scheduling-locally) runs in the offline Compose example. It verifies that Dagu honors a non-UTC timezone and records successful and failed runs.

## Test agent isolation

After building both agent images, run [check-agents.sh](check-agents.sh). It starts two temporary Compose projects with networking disabled and [fake CLIs](fake-agent.py) mounted over the binaries. It tests workflow discovery, prompt delivery, key selection and permissions, client timeouts, error handling, Dagu invocation and history after restart. It also replaces keys and login files while the scheduler runs. The tests reject worker-mounted paths and aliases, then exercise expiry, account changes, permission changes, replacement links, recovery after renewal, isolation of refresh tokens and removal of temporary CLI files.

The fake clients deliberately echo synthetic credentials. The suite checks terminal output and Dagu logs, including an in-flight rotation between reading a login and printing the answer. The suite also tests cleanup after a two-second Dagu timeout, a terminal Ctrl-C and a SIGTERM sent only to the `praxis ask` launcher.

[The Codex header check](check-codex-auth.py) runs the installed CLI against a loopback HTTP server inside a network-disabled container. It requires the expected bearer token and account ID on the model request. Checking local login status alone cannot confirm that the CLI sends both headers. No real account or model is involved.

## Reproduce the checks

Start at the root of the Daily Praxis checkout. Use Node.js with built-in SQLite and TypeScript support on macOS or Linux. The example uses Node 26.7.0. Run the source checks in a fresh extraction. No Claude-Mem installation, account or real session is needed. The curl command downloads public source code. The checks themselves use local files.

```bash
set -eu
tests="$PWD/tests/synthetic"
work=$(mktemp -d)
rev=790093ff8449a213253d6579cb4063cf0d5ddfbf
curl -fsSL "https://codeload.github.com/thedotmack/claude-mem/tar.gz/$rev" -o "$work/source.tar.gz"
cd "$work"
if command -v sha256sum >/dev/null; then
  verify=(sha256sum)
else
  verify=(shasum -a 256)
fi
echo '20ecd41bb955f1c7793ae0f1e01fe2c0bb630834fcc90a405af4116e19946941  source.tar.gz' | "${verify[@]}" -c -
tar -xzf source.tar.gz
cd "claude-mem-$rev"
node "$tests/check-source.mjs"
```

The [adapter](pinned.mjs) selects specific functions from this [Claude-Mem revision](https://github.com/thedotmack/claude-mem/tree/790093ff8449a213253d6579cb4063cf0d5ddfbf). It substitutes fixture settings, a role check and a SQLite compatibility layer. The launcher uses a temporary home and a stub worker. Source drift requires a fresh review.
