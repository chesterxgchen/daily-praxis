# Read-only source connectors

Run one connector for each private queue in the scheduler image. It reads GitHub or Jira Cloud over HTTPS and publishes one local snapshot for a separate worker. The connector has no model, shell access to the host, or API operations to assign, post, approve or merge.

## Try a synthetic queue

From the repository root after [building the images](../docs/agent-containers.md), run the following command. Docker disables networking and discards the sample output on exit. Only this example prints the snapshot.

```bash
docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp:mode=1777 --tmpfs /exchange:mode=1777 \
  --env HOME=/tmp --env DAGU_HOME=/tmp/dagu \
  --volume "$PWD/connectors:/connectors:ro" \
  "${PRAXIS_IMAGE_REPOSITORY:-daily-praxis}:scheduler" \
  sh -ec 'dagu start /connectors/example.yaml && cat /exchange/source.json'
```

The [example](example.yaml) runs once. Its [fixture](fixture.json) requires only this structure.

```json
{"queue":"demo","source":"fixture","items":[{"id":"42","title":"Preview issue","revision":"v1"}]}
```

Each item needs three non-empty strings. Use a unique `id` (up to 128 characters), a `title` and a `revision` (up to 256 characters). The connector reports missing fields and duplicate IDs separately without logging item data. To simulate an update, change a private copy of the fixture and bump its revision. Optional fields include `status`, `author`, `owner`, `body`, HTTPS `url`, `labels`, `updated_at`, `comments`, `reviews`, `checks`, `files` and `head`. Fixture mode reads no credentials.

## Configure one live queue

Keep the configuration, credentials and output under separate directories in ignored `local/` space. Give every queue its own exchange and a stable name of 1–63 lowercase letters, digits, underscores or hyphens, starting with a letter. Choose one object for the private `source.json` configuration.

```json
{"source":"github-issues","queue":"issues","repository":"example/sample"}
```
```json
{"source":"github-prs","queue":"reviews","repository":"example/sample"}
```
```json
{"source":"jira","queue":"tickets","site":"example.atlassian.net","project":"DEMO"}
```

| Container path | Mount and purpose |
| --- | --- |
| `/connectors` | This code directory, read-only |
| `/config` | Trusted configuration directory containing `source.json`, read-only |
| `/run/credentials` | Dedicated private directory, read-only, visible only to this connector |
| `/exchange` | Private writable directory for the snapshot. Mount this directory read-only in the consumer. |

Use a non-root deployment UID that owns the private directories (mode 0700) and files (0600). Mount directories so atomic file replacements remain visible on Linux and macOS. Keep credentials outside every directory shared with the agent or UI. Place one single-line raw API token in `token`. For Jira, also place the account address in `email`. The connector rereads both on each run and rejects linked files. Keep secrets out of arguments, environment variables and the config.

- GitHub.com uses a repository-scoped read token for issues. PR queues also need pull request and check reads. Only open items are included. The issues queue excludes PRs.
- Jira Cloud uses an email and API token accepted at the trusted site hostname. The connector checks the account and project before searching for tickets outside the Done status category. For a scoped API token, add the site's lowercase UUID as `cloud_id` to route REST requests through `api.atlassian.com/ex/jira/<cloud_id>`. The configured site still supplies browser links.

Run this command **inside the connector container** with outbound HTTPS to its source. Set the Dagu schedule and timeout privately. The offline example's short timeout is for the fixture only. A PR scan normally makes six additional requests per open PR for discussion, inline comments, reviews, changed files, check runs and a final PR detail check. A multi-page GitHub scan also reads the listing a second time. Budget for source rate limits and avoid overlapping scans. HTTP 403 with `Retry-After` signals a rate limit even when the primary quota has requests left.

```bash
python3 /connectors/fetch.py --config /config/source.json --output /exchange/source.json
```

## Check a connection

Run this inside the connector container, using the queue name from the configuration.

```bash
python3 -B /connectors/probe.py --config /config/source.json --queue issues
```

The check rereads the configuration and credentials each time. GitHub receives a request for one entry from the configured listing. Jira checks the account and project, then requests one issue key. An empty listing is valid. A successful check establishes listing access only. A full scan can still fail on additional endpoints such as PR checks. Fixture mode validates local data with no external request.

The command returns a short diagnostic and exits nonzero on failure. It never publishes a snapshot. Mount the trusted settings **directory** read-only at `/config` so the next check sees atomic replacements. A single-file bind can keep the old file after a rename. Keep the credential directory separate.

For the optional [dashboard button](../overview/README.md#check-connection-now), add `--socket /var/lib/praxis/probe.sock` to the command. This keeps a connector process listening for explicit checks. Give that process a dedicated writable socket volume and only the read-only connector code, configuration and credentials it needs. The [offline Compose example](../examples/step5/compose.yaml) uses a fixture and disables networking. A live connector needs HTTPS access to its source.

## Snapshot and failures

A successful scan atomically replaces `/exchange/source.json` with `schema: 1`, `queue`, `source`, UTC `fetched_at` and `items`. Live item revisions incorporate the selected evidence, including PR head, reviews, file excerpts and checks. Treat all source content as untrusted and keep snapshots private. A diff excerpt does not establish a complete review or whether every required check passed.

GitHub reads the listing pages consecutively before fetching details. After collecting the evidence for each PR, it checks that the PR is still open and unmerged and that the draft flag, head, base and source metadata still match. If one open PR changes, the connector discards its first set of evidence and fetches that PR’s evidence once more using the refreshed details. This costs six extra requests. A confirmed closed or merged PR drops out of the snapshot. A second change during the retry or a failed confirmation stops the scan.

Each review retains its `commit_id` and a `head_status` of `current`, `stale` or `unknown` when GitHub omitted the commit. These fields affect the item revision. A review on an older commit provides historical context only.

For a multi-page GitHub queue, the connector checks the ordered item numbers again before publication, including PRs skipped by the issues queue. This catches an item slipping across a page boundary after another item closes. If the ordered list changes, the connector publishes a failure and asks for a retry on the next scheduled poll. GitHub can still change between requests or after the final check.

Jira descriptions and comments preserve mentions, status text, UTC dates, card URLs, link destinations and code block boundaries as plain text. The connector never follows embedded links or renders HTML. Unsupported or incomplete content, such as an unavailable attachment, marks the item `incomplete` while preserving readable text.

The connector follows up to 20 pages per listing pass. GitHub listing data and the final snapshot each have a 32 MiB budget. The connector rejects queues exceeding 500 items. It previews up to 100 records per discussion, review, file or check endpoint, 8,192 characters per description, 2,048 per comment and 4,096 per file patch (24,000 total per PR). `incomplete: true` flags possible truncation or missing evidence. Open the source for attachments, full rich text, longer threads, complete diffs and legacy commit statuses.

API, credential and scan failures produce a nonzero exit and an `error` object with `reason` and `next` in place of `items`. The consumer should preserve its last successful data and skip analysis. A killed process, unreadable configuration or unwritable output can leave the prior file in place. Check the run status and freshness before acting. The connector never follows redirects or logs raw API error bodies.

## Offline tests

```bash
docker run --rm --network none --read-only --cap-drop ALL --tmpfs /tmp:mode=1777 \
  --volume "$PWD/connectors:/connectors:ro" \
  "${PRAXIS_IMAGE_REPOSITORY:-daily-praxis}:scheduler" \
  python3 -B -m unittest discover -s /connectors -v
```
