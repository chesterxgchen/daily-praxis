# Turn changed items into private drafts

Run one check per queue. The first successful snapshot establishes a baseline without contacting a model. Later checks send new or revised items to the assigned agent. The resulting drafts stay in the worker's private state. Nothing posts a comment, approves a PR or changes a ticket.

## Try three checks offline

Run from the repository root with Docker on macOS or Linux.

```bash
./install/install-dagu.sh scheduler
./workflow/demo.sh
```

The [demo](demo.sh) runs [Dagu](demo.yaml) in a disposable container with networking disabled. It records an existing request, changes its revision and repeats the same revision. Expect one simulated call and one draft across three checks. The container discards its state on exit. The demo uses no credentials.

## Connect a private worker

1. Prepare one [Codex or Claude Code worker](../docs/agent-containers.md) and a trusted role file. [role.md](role.md) is a starting point. Keep provider logins with the offline credential reader and source credentials with the process that creates snapshots.
2. Mount the repository's `workflow/` at `/workflow` and the source **directory** at `/exchange`, both read-only. Mount a private, writable directory such as `local/reviewer/data/` at `/data`. Use one directory per queue and agent. Grant the worker's UID access and keep credentials outside all three mounts. Mounting the directory lets the worker see atomic snapshot replacements.
3. Confirm the evidence is allowed to go to your provider. A live invocation sends role instructions and source evidence and can incur charges. Check the timezone, daily allowance and schedule before enabling a Dagu step like this one.

```yaml
working_dir: /work
timeout_sec: 400
steps:
  - id: draft
    run: >-
      python3 /workflow/run.py --queue issues --source /exchange/source.json
      --state /data --role /work/roles/example.md --agent reviewer --limit 8
```

This step has no schedule. Run it even after a failed fetch so the overview can display the source failure. The fetcher must publish an error snapshot when a check fails. Without that signal, a previous successful file can still appear fresh.

| Setting | Effect |
| --- | --- |
| `--queue issues` | Checks the expected identity and labels a missing first snapshot. Otherwise the snapshot supplies the queue. |
| `--limit 8` | Allows eight model calls per local calendar day across this queue. Zero pauses model calls. |
| `--max-items 2` | Processes at most two changes per check. Waiting items carry forward. |
| `--max-attempts 2` | Allow one initial attempt and one retry per item revision. A two-pass review counts as one attempt and uses up to two calls. |
| `--max-age 86400` | Rejects successful snapshots older than one day. Match the limit to the fetch cadence. |
| `--timeout 155` | Sets the client timeout in seconds per call. Give Dagu more than the total of all possible calls and time for cleanup. |
| `--two-pass` | For `github-prs` only. Ask the same agent for findings and then independently check those findings against the evidence. Only the final review becomes a draft. Allow two calls per item and increase the Dagu timeout accordingly. |
| `--demo` | Use labeled canned answers. The worker refuses to mix demo and provider state. |

## Supply the evidence

Publish an entire UTF-8 JSON snapshot with an atomic rename. This example shows the shape. Set `fetched_at` to the actual UTC fetch time.

```json
{
  "schema": 1,
  "queue": "issues",
  "source": "github-issues",
  "fetched_at": "2026-07-01T12:00:00Z",
  "items": [
    {"id": "42", "title": "Example request", "revision": "r1", "body": "An example report."}
  ]
}
```

- Use `github-issues`, `github-prs`, `jira` or `fixture`. Supply a unique string ID, title and revision per item. Change the revision whenever relevant evidence changes. Removed items lose their current draft. A reappearing item qualifies again.
- Keep the file within 32 MiB and 500 items, with IDs up to 128 characters and revisions up to 256. The overview preserves details such as comments and file changes. Set `incomplete: true` on an item if evidence is partial. The prompt flags gaps and limits evidence to 48,000 characters. For large PRs, both passes prioritize files and checks. Reviews and comments each get reserved space so a long description or comment thread cannot crowd out recent reviews. The worker selects whole entries newest first in each group, then presents them in chronological order. For equal or missing timestamps it prefers later source entries. Reviews on older or unknown commits provide historical context only. The snapshot still contains all the evidence the source supplied. Treat source text and model output as untrusted data.
- On failure, replace `items` with e.g. `"error": {"reason": "Access denied.", "next": "Check the source account."}`. Use safe, actionable messages. Exclude secrets and raw API diagnostics.

## Check results and recover

`/data/overview.json` is the atomic checkpoint. It records the last successful fetch, source items, processed revisions, current and recent drafts, up to 100 runs and 200 model sessions. A draft links its exact revision and session IDs. The worker rechecks the item after each call and discards superseded results. Private source evidence and drafts belong in this directory. The scheduler gets a short summary.

The worker skips concurrent polls for the same queue. A failed run exits nonzero. Review availability depends on what failed.

- **An item changes during drafting.** The worker discards the result, records the failed session and continues with other items. The call still counts. Other current drafts remain reviewable. The new revision is eligible on the next check.
- **One agent request fails.** The failed session identifies the item, revision and cause. The worker continues with other items within the check limit. Current drafts stay reviewable while the queue is waiting. The worker gives new changes priority and attempts each item at most once per check. After two failed attempts it pauses that revision. A new revision resets the count. To retry after fixing a provider problem, raise `--max-attempts` for one check. This applies to all pending items in the queue.
- **The source or budget fails.** The workflow blocks all draft decisions. If the budget is unreadable at startup, the failed checkpoint preserves the previous evidence and reports the call count as unavailable. Restore the correct budget and run another check before reviewing drafts. Repairing the file alone does not unlock them.
- **The worker is interrupted.** The next check marks the interrupted run and counts its unfinished session toward the retry limit. Waiting for the next check or for budget without a new failure exits successfully.

A new queue starts with zero calls in `budget.json`. A missing file in an existing queue blocks calls, just like a corrupt file. Keep the entire private state directory together, including the lock files. Restore the correct date and count from trusted records and run a successful check. If you cannot establish today's usage, assume the daily allowance was spent.

`budget.py` reserves a call under a separate lock before each attempt. Interactive workers sharing this allowance must use the same `reserve(state_dir, limit)`, timezone and directory. Failed and interrupted calls count. An interrupted two-pass review restarts from the first pass.

## Finish a scheduled check

Each workflow run records the scheduler's `DAG_RUN_ID` as `dagu_id` when available. The workflow's own run ID still links its sessions. Manual runs work without a scheduler ID.

Python deployments with an additional verification step can call `Worker(args, final_check=verify).check()` under the same queue lock as the CLI. Supply a trusted, repeatable, zero-argument function. It runs after intake on normal and waiting polls, including polls with no new work. Initial baselines and failed source reads skip it. Keep the check within the scheduler deadline.

The dashboard shows the run as **running** and blocks decisions until verification finishes. Return `True` to confirm success. Raise `Problem(reason, next_action)` with safe, actionable text to report a failure. Any other return value or unexpected exception produces a generic failure. The next successful check restores current drafts without repeating completed model calls.

## Test

```bash
docker run --rm --pull never --network none --read-only --tmpfs /tmp:mode=1777,exec \
  --mount "type=bind,src=$PWD/workflow,dst=/workflow,readonly" \
  "${PRAXIS_IMAGE_REPOSITORY:-daily-praxis}:scheduler" python3 -B /workflow/test_workflow.py -v
```

Only the tests need an executable temporary directory for synthetic CLI stubs.
