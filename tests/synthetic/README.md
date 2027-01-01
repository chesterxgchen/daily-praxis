# Rerun the isolated Claude-Mem checks

These [checks](check-source.mjs) exercise selected functions from the pinned Claude-Mem source. They use generated messages and a stub worker. They do not launch an observer, a model server or a capture job.

## What the checks cover

| Check | Observed behavior | Remaining limit |
| --- | --- | --- |
| [Claude-Mem launcher and Stop helpers](check-source.mjs) | The literal tool-hook switch blocked the configured pre-tool, post-tool and failed-tool events. A stub saw the control events, user prompt and Stop. Archive and deliverable helpers defaulted on and respected the proposed opt-outs. | A stub replaces the worker. This cannot verify every installed hook or storage destination. |
| [Transcript and storage](check-source.mjs) | The observer prompt omitted a rejection in the middle of a long message. A separate synthetic reader located its UUID, block and offset. With the archive off, both speakers still generated SQLite segment rows. Turning off segments also disabled the observer check. Deleting the session cleared its segment rows. | The reader is a fixture exercise. The SQLite test uses the original table, chunking and triggers with a Node database adapter. It does not certify erasure of a real installation. |
| Project filter | With the default empty exclusions the filter accepted the approved project, an unrelated sibling and an empty working directory. | The default filter cannot enforce permission to capture only a specific project or session. |

## Reproduce the checks

Start at the root of the Daily Praxis checkout. This run used macOS on Apple Silicon and Node 26.7.0 with built-in SQLite and TypeScript support. Run the source checks in a fresh extraction. No Claude-Mem installation, account or real session is needed. The curl command downloads public source code. The checks themselves use local files.

```bash
set -eu
tests="$PWD/tests/synthetic"
work=$(mktemp -d)
rev=790093ff8449a213253d6579cb4063cf0d5ddfbf
curl -fsSL "https://codeload.github.com/thedotmack/claude-mem/tar.gz/$rev" -o "$work/source.tar.gz"
cd "$work"
echo '20ecd41bb955f1c7793ae0f1e01fe2c0bb630834fcc90a405af4116e19946941  source.tar.gz' | shasum -a 256 -c -
tar -xzf source.tar.gz
cd "claude-mem-$rev"
node "$tests/check-source.mjs"
```

The [adapter](pinned.mjs) selects specific functions from this [Claude-Mem revision](https://github.com/thedotmack/claude-mem/tree/790093ff8449a213253d6579cb4063cf0d5ddfbf). It substitutes fixture settings, a role check and a SQLite compatibility layer. The launcher uses a temporary home and a stub worker. Source drift requires a fresh review.
