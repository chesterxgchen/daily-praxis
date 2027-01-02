# Work overview

Open one local page to see who owns each assignment, what is waiting and which sessions need a decision. Select an item, workflow check, session or draft to inspect its evidence and continue the conversation in the same window.

## Try it offline

From the repository root, use Docker Compose v2 with the scheduler image. Build it once if needed.

```sh
./install/install-dagu.sh scheduler
docker compose -f overview/compose.yaml up -d --wait
```

Open [the work overview](http://127.0.0.1:18766/). Set `OVERVIEW_PORT` before starting if that port is in use. All three queues use synthetic snapshots, scripted answers and temporary storage. No credentials, model calls or schedules are involved.

1. Choose **View failure** to see why ticket intake stopped. The last successful snapshot remains available. Open **DEMO-7** to see priority, components and fix version.
2. Select **Change review**, then **119**. Expand **Reviews**, **Checks** and **Files**. Select a related session to trace the draft back to the review.
3. Filter **Activity** by **Failures**. Open the workflow check labeled **Model request failed** and follow **Analysis · 42 · failed**. Return via **Workflow check · failed** to see the original run. The later successful attempt for the same issue has its own link. Links use the session’s `run_id` and only appear while both records are available.
4. Open a draft and choose **Conversation**. Send a question, then return to **Details**. Mark the draft verified and record your decision. These actions only update the private journal.
5. Use the refresh button to reread the workers. The page also refreshes once per minute while an assignment's **Details** tab is visible and idle. It leaves open records, conversations and unsent text alone. The page reports the source timestamp separately from the page update time. Refreshing never starts a source or model call.

Stop the disposable demo and remove its socket volumes with

```sh
docker compose -f overview/compose.yaml down -v
```

The [integrated example](../examples/step5/README.md) follows a source change through collection, analysis and review. It requires all three modules in one checkout, `connectors/`, `workflow/` and `overview/`.

## Check connection now

An assignment with a configured [connector check](../connectors/README.md#check-a-connection) has a **Check connection now** button. Use it after resolving a network or login problem. The result stays in this browser tab. A successful check leaves the last workflow status, draft decisions and model allowance unchanged. Run a successful workflow check to restore review access.

To enable it, mount only that connector's dedicated socket volume read-only in the web service at `/probes/QUEUE`. For example, the issues queue uses `/probes/issues/probe.sock`. Use the same non-root UID on both ends. The web service sends one fixed request to the socket and never needs the connector configuration or credentials. Leave the volume unmounted to omit this feature.

For checks started by Dagu, open a workflow check under **Activity** and use the **Dagu run** ID to locate the same attempt in scheduler history.

## Connect a private deployment

Keep all real state, roles and configuration outside version control. Use one worker per queue and the same non-root UID for the workflow, worker and web services. Mount this directory read-only at `/app`. The demo Compose file illustrates socket sharing. Replace its fixture commands and temporary state for real work.

| Service | Configuration |
|---|---|
| Worker | Run `python3 -B /app/worker.py --queue issues --state /data`. Mount the queue's private workflow state at `/data` and a dedicated writable volume at `/var/lib/praxis`. The default mode supports inspection and private decisions with live chat disabled. |
| Web | Run `python3 -B /app/server.py --queues issues reviews --port 8765`. List only configured queues. Mount each worker's socket volume read-only at `/channels/<queue>`. Publish **only** `127.0.0.1:8765:8080`. The port argument must match the host port. |
| Optional live conversation | Run the worker in the chosen agent image with `--live --role /work/roles/example.md`. Mount the credential reader channel at `/run/praxis`, the role file and the workflow module at `/workflow` read-only. Give this worker writable temporary space at `/tmp`. Never share the credential channel with the web container. Match the workflow timezone. The worker uses the shared daily budget and calls `praxis-agent` over stdin. |

The web container has no workflow state mount, credentials or model CLI. It accepts local hostnames and requires same-origin JSON requests for record access and actions. **Use this on a trusted single-user machine.** Local processes and other users with access to the port can impersonate the owner. Keep the port off shared networks. The page has no login or multi-user authorization.

The worker reads the queue's atomically replaced `overview.json` (schema 1, up to 64 MiB). [The synthetic fixture](demo.py) illustrates the format. Each item needs an ID, title and revision. Evidence can include comments, reviews, checks, files and partial patches. Only HTTPS source links are clickable. Missing or partial evidence requires checking the original source.

Delivery, verification and owner acceptance are distinct. Verification and decisions bind to the specific queue, agent, item, source revision, draft ID and text. A changed or superseded version cannot inherit acceptance. A failed source or budget check blocks all decisions, as do running or old snapshots. A failed model request affects only that item. Other current drafts stay reviewable while the queue waits for a retry. Set `--max-age` to the maximum acceptable source age in seconds, default 86400. Decisions never post replies, approve pull requests, update tickets or start revisions.

With `--live`, the worker rechecks the shared budget when you refresh or submit a decision. A missing, unreadable or invalid budget blocks both conversations and decisions, even with an old tab open. Restore the correct count and refresh. If a scheduled check also failed, run a successful check first. Workers without live chat rely on the budget status in the latest workflow snapshot. Reaching the daily limit stops new calls and still allows draft decisions.

Each item conversation shows the title and revision you are discussing. If the item changes, the worker rejects a question for the previous revision before reserving a call. Refresh to review the new evidence, then reopen **Conversation**. Your unsent text remains available. Each revision starts a separate thread. Older messages remain in the journal and stay out of the new prompt.

Messages and decisions stay in `/data/reviews.sqlite` until you remove that private state. The page shows the last 50 events per record. A live question sends the selected record, assignment status, role instructions and up to six recent events to the configured model provider. Reserved calls count even on provider failure. Closing the tab does not cancel a running request. Demo mode uses a separate journal and scripted replies.

## Test

Run the offline standard-library tests in the scheduler image. They exercise the HTTP boundary, snapshot isolation, stale drafts, owner decisions and the conversation budget with a mocked agent.

```sh
docker compose -f overview/compose.yaml run --rm --no-deps issues python3 -B -m unittest discover -s /app -v
```
