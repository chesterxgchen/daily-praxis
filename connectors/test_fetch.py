"""Offline protocol tests. Only synthetic credentials and source responses are used."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fetch

ISSUES = {"queue": "bugs", "source": "github-issues", "repository": "example/sample"}
PULLS = dict(ISSUES, source="github-prs")
JIRA = {"queue": "tasks", "source": "jira", "site": "example.atlassian.net", "project": "DEMO"}
ISSUE = {
    "number": 1,
    "title": "Short title",
    "state": "open",
    "body": None,
    "comments": 0,
    "updated_at": "2026-01-01T00:00:00Z",
    "labels": [{"name": "bug"}],
}
COMMENT = {
    "user": {"login": "writer"},
    "body": "Evidence",
    "html_url": "https://github.com/example/sample/issues/1#comment",
    "created_at": ISSUE["updated_at"],
}
KEY = "synthetic-credential"


class FetchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "source.json"
        private = Path(temp.name) / "private"
        private.mkdir(mode=0o700)
        self.key = private / "token"
        for filename, value in (("token", KEY), ("email", "reader@example.org")):
            path = private / filename
            path.write_text(value + "\n")
            path.chmod(0o600)
        self.enterContext(patch.object(fetch, "CREDENTIALS", private))
        self.connection = self.enterContext(patch.object(fetch, "HTTPSConnection"))
        self.connection.side_effect = AssertionError("Unexpected network request")

    def snapshot(self, config, responses=(), error=None):
        stream = StringIO()
        with redirect_stderr(stream), redirect_stdout(stream), patch.object(
            fetch, "get", side_effect=responses
        ) as self.api:
            result = fetch.run(config, self.output)
        self.assertEqual(result, int(bool(error)), stream.getvalue())
        data = self.output.read_text()
        self.assertNotIn(KEY, data + stream.getvalue())
        snapshot = json.loads(data)
        self.assertEqual(snapshot["schema"], 1)
        self.assertEqual(snapshot["source"], config["source"])
        if error:
            self.assertNotIn("items", snapshot)
            self.assertIn(error, snapshot["error"]["reason"])
            self.assertTrue(snapshot["error"]["next"])
            return
        self.assertNotIn("error", snapshot)
        return snapshot["items"]

    def test_example_and_atomic_replacement(self):
        config = json.loads(Path(__file__).with_name("fixture.json").read_text())
        self.assertEqual(self.snapshot(config), config["items"])
        with self.output.open() as previous:
            self.snapshot(dict(config, items=[]))
            self.assertEqual(json.load(previous)["items"], config["items"])
            self.assertEqual(json.loads(self.output.read_text())["items"], [])
            self.assertEqual(self.output.stat().st_mode & 0o077, 0)
        self.snapshot(dict(config, items=config["items"] * 2), error="Duplicate item ID")
        self.snapshot(dict(config, items=[dict(config["items"][0], url="javascript:bad()")]), error="Invalid")

    def test_fixture_requires_nonempty_fields(self):
        config = {"source": "fixture", "queue": "demo"}
        for item in (
            {"id": "1", "title": "Missing revision"},
            {"id": 42},
            {"id": "1", "title": " ", "revision": "v1"},
        ):
            self.snapshot(dict(config, items=[item]), error="non-empty id, title and revision strings")
        self.snapshot(
            dict(config, items=[{"id": "a" * 129, "title": "Example", "revision": "v1"}]),
            error="length limit",
        )

    def test_fixture_rejects_malformed_evidence(self):
        item = {"id": "42", "title": "Example", "revision": "v1"}
        for invalid in (
            {"labels": "bug"},
            {"comments": [None]},
            {"reviews": [{"url": "http://example.org"}]},
        ):
            self.snapshot(
                {"source": "fixture", "queue": "demo", "items": [dict(item, **invalid)]}, error="Invalid"
            )

    def test_no_partial_scan_on_errors_or_overflow(self):
        self.snapshot(ISSUES, [[ISSUE]])
        with patch.object(fetch, "PAGE_SIZE", 1):
            self.snapshot(ISSUES, [[ISSUE], fetch.http_failure(401)], error="401")
            with patch.object(fetch, "MAX_PAGES", 1):
                self.snapshot(ISSUES, [[ISSUE]], error="scan limit")
        with patch.object(fetch, "MAX_ITEMS", 1):
            self.snapshot(ISSUES, [[ISSUE, dict(ISSUE, number=2)]], error="scan limit")

    def test_issue_pagination_omits_prs(self):
        with patch.object(fetch, "PAGE_SIZE", 2):
            result = self.snapshot(
                ISSUES, [[{"pull_request": {}}, dict(ISSUE, comments=1)], [COMMENT], [dict(ISSUE, number=2)]]
            )
        self.assertEqual([r["id"] for r in result], ["1", "2"])
        self.assertEqual(result[0]["comments"][0]["author"], "writer")
        self.assertEqual(self.api.call_args.kwargs["page"], 2)
        self.assertEqual(self.api.call_args.args[2], "Bearer " + KEY)

    def test_pr_review_evidence_and_revision(self):
        pr = dict(ISSUE, head={"sha": "a" * 40}, base={"sha": "b" * 40}, draft=False, changed_files=1)
        change = {
            "filename": "demo",
            "status": "modified",
            "additions": 1,
            "deletions": 0,
            "patch": "+x" * 4000,
        }
        check = {"name": "lint", "status": "completed", "conclusion": "success"}
        pages = [
            [pr],
            [],
            [dict(COMMENT, path="demo", line=1)],
            [dict(COMMENT, state="COMMENTED")],
            [change],
            pr,
            {"check_runs": [check], "total_count": 1},
        ]
        item = self.snapshot(PULLS, pages)[0]
        self.assertTrue(item["incomplete"])
        self.assertEqual(len(item["files"][0]["patch"]), 4096)
        self.assertEqual(item["comments"][0]["path"], "demo")
        self.assertEqual(item["reviews"][0]["state"], "COMMENTED")
        self.assertEqual(self.snapshot(PULLS, pages)[0]["revision"], item["revision"])
        check["conclusion"] = "failure"
        self.assertNotEqual(self.snapshot(PULLS, pages)[0]["revision"], item["revision"])
        pages[5] = dict(pr, head={"sha": "c" * 40})
        self.snapshot(PULLS, pages, error="changed during")

    def test_jira_permission_preflight_and_cursor(self):
        fields = {
            "summary": "First",
            "updated": ISSUE["updated_at"],
            "status": {"name": "Open"},
            "description": {"type": "doc", "content": [{"type": "text", "text": "Details"}]},
            "comment": {"total": 2, "comments": [{"id": "5", "body": "Discussion", "created": "2026-01-01"}]},
        }
        pages = [
            {"accountId": "example"},
            {"key": "DEMO"},
            {"issues": [{"key": "DEMO-1", "fields": fields}], "nextPageToken": "second"},
            {"issues": [], "isLast": True},
        ]
        item = self.snapshot(JIRA, pages)[0]
        self.assertTrue(item["incomplete"])
        self.assertEqual(item["body"], "Details")
        self.assertIn("focusedCommentId=5", item["comments"][0]["url"])
        self.assertEqual(self.api.call_args.kwargs["nextPageToken"], "second")
        self.assertTrue(self.api.call_args.args[2].startswith("Basic "))
        self.snapshot(JIRA, pages[:3] + [{"issues": [], "isLast": False}], error="Invalid")
        self.snapshot(JIRA, [fetch.http_failure(403)], error="403")
        self.assertEqual(self.api.call_count, 1)

    def test_jira_scoped_token_gateway_and_search_warning(self):
        cloud_id = "12345678-0000-0000-0000-0123456789ab"
        config = dict(JIRA, cloud_id=cloud_id)
        self.snapshot(
            config,
            [
                {"accountId": "reader"},
                {"key": "DEMO"},
                {"issues": [], "isLast": True, "warningMessages": [KEY]},
            ],
            error="search warning",
        )
        self.assertEqual(self.api.call_args.args[0], "api.atlassian.com")
        self.assertEqual(self.api.call_args.args[1], f"/ex/jira/{cloud_id}/rest/api/3/search/jql")
        self.snapshot(dict(JIRA, cloud_id="../"), error="Invalid")
        self.api.assert_not_called()

    def test_do_not_send_credentials_to_other_hosts_or_follow_redirects(self):
        self.snapshot(dict(JIRA, site="example.atlassian.net.evil.test"), error="Invalid")
        self.api.assert_not_called()
        self.snapshot(dict(ISSUES, repository="../example"), error="Invalid")
        self.api.assert_not_called()
        self.connection.side_effect = None
        response = self.connection.return_value.getresponse.return_value.__enter__.return_value
        response.status = 302
        with self.assertRaises(fetch.Problem) as exc:
            fetch.get("api.github.com", "/repos/example/sample/issues", KEY)
        self.assertIn("redirect", exc.exception.error["reason"])
        self.assertEqual(self.connection.return_value.request.call_count, 1)
        self.assertEqual(self.connection.return_value.request.call_args.args[0], "GET")
        response.read.assert_not_called()

    def test_private_rotating_credentials(self):
        self.snapshot(ISSUES, [[dict(ISSUE, body=KEY)]], error="sensitive")
        replacement = self.key.with_name("new")
        replacement.write_text("replacement")
        replacement.chmod(0o600)
        replacement.replace(self.key)
        self.snapshot(ISSUES, [[]])
        self.assertEqual(self.api.call_args.args[2], "Bearer replacement")
        self.key.chmod(0o644)
        self.snapshot(ISSUES, error="token file")
        self.key.chmod(0o600)
        os.link(self.key, replacement)
        self.snapshot(ISSUES, error="token file")
        self.key.unlink()
        self.key.symlink_to(replacement)
        self.snapshot(ISSUES, error="token file")
        self.api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
