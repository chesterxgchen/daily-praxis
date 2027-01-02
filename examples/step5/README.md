# Follow a change from collection to review

This optional example requires `connectors/`, `workflow/` and `overview/` in the same checkout. For an independent dashboard exercise, use the [standalone overview](../../overview/README.md).

From the repository root, with Docker Compose v2 and curl installed, run

```bash
./install/install-dagu.sh scheduler
./examples/step5/demo.sh
```

Open [the dashboard](http://127.0.0.1:18765/). The example uses synthetic data, canned replies and a temporary Compose project. It starts no recurring schedules. You can change the port with `OVERVIEW_PORT`. Press Ctrl-C to remove the demo containers and volumes. Use `./examples/step5/demo.sh --check` to run the checks and exit automatically.

Select the assignment and press **Check connection now**. The isolated connector validates the local fixture and returns a short message. The example also runs this check during a simulated failure and verifies that review stays blocked until the workflow recovers.

1. Open **issue 42**. The first snapshot established a baseline. A follow-up comment about CSV changed the revision and triggered one session.
2. Inspect the **session** and its **private draft**. The workflow generated the draft in demo mode. The browser retrieves it through a queue worker. The web server has no mount for the source snapshot or workflow data.
3. Filter activity to **Failures**. The demo deliberately submitted a record without a revision. Both the connector and the workflow reported a failure. The last good item remained visible and draft decisions were blocked.
4. Check the latest successful run. Restoring the valid snapshot re-enabled review without duplicating the session. Verify the draft and record a private decision. Nothing goes to an external service.

The script runs each check explicitly to make the order repeatable. In a scheduled deployment, have Dagu run collection and workflow checks. Ensure the workflow reads failure snapshots as well as successful ones.
