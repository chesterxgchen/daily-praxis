"""Create a synthetic snapshot exclusively for the offline example and tests."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys


def fixture(queue):
    clock = datetime.now(timezone.utc)

    def stamp(minutes):
        return (clock - timedelta(minutes=minutes)).isoformat()

    issue = dict(
        id="42",
        title="Export skips the final row",
        owner="",
        status="Open",
        revision="r1",
        author="Reporter",
        body="Exporting a three-row table produces only two rows.",
        comments=[dict(author="Maintainer", body="Reproduced with a single page of results.")],
    )
    data = dict(
        schema=1,
        queue=queue,
        demo=True,
        source="fixture",
        agent="Issue triage",
        calls=1,
        limit=8,
        status="ok",
        next="Verify the reproduction steps before accepting the draft.",
        checked_at=stamp(2),
        fetched_at=stamp(2),
        items=[
            issue,
            dict(
                id="48",
                title="Describe import limits in the guide",
                status="Open",
                owner="Docs team",
                revision="r2",
            ),
        ],
        runs=[
            dict(
                id="check-1",
                status="succeeded",
                summary="Prepared one private draft.",
                started_at=stamp(3),
                finished_at=stamp(2),
            )
        ],
        sessions=[
            dict(
                id="session-1",
                run_id="check-1",
                revision="r1",
                status="succeeded",
                item_id="42",
                role="Analysis",
                started_at=stamp(3),
                finished_at=stamp(2),
            )
        ],
        drafts=[
            dict(
                id="draft-1",
                item_id="42",
                revision="r1",
                created_at=stamp(2),
                current=True,
                session_ids=["session-1"],
                text="Compare the exported row count with the source. Add a regression test for one row and for a full page.",
            )
        ],
    )
    if queue == "issues":
        data["calls"] += 1
        error = dict(reason="The model request timed out.", next="Retry with a smaller prompt.")
        data["runs"].insert(
            0,
            dict(
                id="check-0",
                status="failed",
                summary="Model request failed.",
                started_at=stamp(15),
                finished_at=stamp(12),
                error=error,
            ),
        )
        data["sessions"].insert(
            0,
            dict(
                id="session-0",
                error=error,
                run_id="check-0",
                revision="r1",
                status="failed",
                item_id="42",
                role="Analysis",
                started_at=stamp(15),
                finished_at=stamp(12),
            ),
        )
    if queue == "reviews":
        data.update(
            agent="Change review",
            items=[
                dict(
                    id="119",
                    title="Handle single-page exports",
                    revision="r3",
                    author="Contributor",
                    status="In review",
                    body="Include the last row when no additional page is present.",
                    head="a123bcd",
                    draft=False,
                    reviews=[
                        dict(
                            author="Reviewer",
                            state="COMMENTED",
                            body="Please add a single-row case.",
                            commit_id="a123bcd",
                            head_status="current",
                        )
                    ],
                    files=[
                        dict(
                            filename="export.py",
                            status="modified",
                            additions=1,
                            deletions=1,
                            patch="@@ -1 +1 @@\n-return rows[:-1]\n+return rows",
                        )
                    ],
                    checks=[dict(name="Unit tests", status="completed", conclusion="success")],
                )
            ],
        )
        data["sessions"][0].update(role="Review", item_id="119", revision="r3")
        data["drafts"][0].update(
            item_id="119",
            revision="r3",
            text="Ask for coverage of the one-row case. The existing checks passed.",
        )
    if queue == "tickets":
        error = dict(
            reason="The source rejected its login.",
            next="Reconnect the source account and wait for the next check.",
        )
        data.update(
            agent="Ticket intake",
            status="failed",
            error=error,
            next=error["next"],
            calls=0,
            items=[
                dict(
                    id="DEMO-7",
                    title="Import stalled on a large sheet",
                    revision="v1",
                    status="Open",
                    priority="High",
                    issue_type="Bug",
                    components=["Import"],
                    fix_versions=["1.3"],
                )
            ],
            fetched_at=stamp(30),
            sessions=[],
            drafts=[],
        )
        data["runs"][0].update(status="failed", summary="Could not refresh the ticket list.", error=error)
    return data


if __name__ == "__main__":
    Path("/tmp/overview.json").write_text(json.dumps(fixture(sys.argv[1])))
