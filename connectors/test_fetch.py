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
PR = dict(ISSUE, head={"sha": "a" * 40}, base={"sha": "b" * 40}, draft=False, changed_files=0)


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
            pages = [[{"number": 3, "pull_request": {}}, dict(ISSUE, comments=1)], [dict(ISSUE, number=2)]]
            result = self.snapshot(ISSUES, [*pages, [COMMENT], *pages])
            self.assertEqual([c.kwargs.get("page") for c in self.api.call_args_list], [1, 2, None, 1, 2])
        self.assertEqual([r["id"] for r in result], ["1", "2"])
        self.assertEqual(result[0]["comments"][0]["author"], "writer")
        self.assertEqual(self.api.call_args.kwargs["page"], 2)
        self.assertEqual(self.api.call_args.args[2], "Bearer " + KEY)

    def test_github_page_shift_rejects_silent_omission(self):
        issues = [dict(ISSUE, number=i) for i in range(1, 103)]

        def closing_queue(host, path, auth, **params):
            start = (params["page"] - 1) * 100
            page = issues[start : start + 100]
            if len(issues) == 102:
                issues.pop(0)  # #101 moves onto the first page before page two is read.
            return page

        self.snapshot(ISSUES, closing_queue, error="changed during")
        self.assertIn("next scheduled poll", json.loads(self.output.read_text())["error"]["next"])

    def test_github_rechecks_even_an_empty_final_page(self):
        with patch.object(fetch, "PAGE_SIZE", 2):
            two = [ISSUE, dict(ISSUE, number=2)]
            self.snapshot(ISSUES, [two, [], two, [dict(ISSUE, number=3)]], error="changed during")
            self.snapshot(ISSUES, [two, [], two[::-1], []], error="changed during")

    def test_single_changed_pr_rebuilds_all_evidence_without_rescanning_others(self):
        stable = dict(PR, number=2)
        new_sha = "c" * 40
        revised = dict(
            PR,
            updated_at="2026-01-02T00:00:00Z",
            title="Updated",
            head={"sha": new_sha},
            draft=True,
            assignee={"login": "owner"},
            labels=[],
            changed_files=1,
        )
        change = dict(filename="new.py", status="added", additions=1, deletions=0, patch="+new")
        checks = {"check_runs": [], "total_count": 0}
        review = dict(COMMENT, state="APPROVED", commit_id=new_sha)
        pages = [
            [stable, PR],
            [],
            [],
            [],
            [],
            checks,
            stable,
            [dict(COMMENT, body="Old")],
            [],
            [],
            [],
            checks,
            revised,
            [dict(COMMENT, body="New")],
            [],
            [review],
            [change],
            checks,
            revised,
        ]
        rows = self.snapshot(PULLS, pages)
        self.assertEqual([r["id"] for r in rows], ["2", "1"])
        item = rows[1]
        self.assertEqual(item["title"], "Updated")
        self.assertEqual(item["owner"], "owner")
        self.assertTrue(item["draft"])
        self.assertEqual(item["head"], new_sha)
        self.assertEqual([c["body"] for c in item["comments"]], ["New"])
        self.assertEqual(item["reviews"][0]["head_status"], "current")
        self.assertEqual(item["files"][0]["filename"], "new.py")
        self.assertNotIn("incomplete", item)
        self.assertEqual(self.api.call_count, len(pages))
        self.assertTrue(self.api.call_args_list[-2].args[1].endswith(f"commits/{new_sha}/check-runs"))

    def test_closed_or_merged_pr_confirmed_and_omitted(self):
        for change in ({"state": "closed"}, {"merged": True}, {"merged_at": ISSUE["updated_at"]}):
            with self.subTest(change=change):
                closed = dict(PR, **change)
                pages = [[PR], [], [], [], [], {"check_runs": [], "total_count": 0}, closed]
                self.assertEqual(self.snapshot(PULLS, [*pages, closed]), [])
                self.snapshot(PULLS, [*pages, PR], error="changed during")

    def test_second_change_aborts_the_scan(self):
        for change in (
            {"draft": True},
            {"title": "Edited"},
            {"body": "New content"},
            {"assignee": {"login": "reviewer"}},
            {"labels": []},
            {"updated_at": "2026-01-01T12:00:00Z"},
            {"head": {"sha": "c" * 40}},
            {"base": {"sha": "d" * 40}},
        ):
            with self.subTest(change=change):
                latest = dict(PR, **change)
                evidence = [[], [], [], [], {"check_runs": [], "total_count": 0}]
                pages = [[PR], *evidence, latest, *evidence, PR]
                self.snapshot(PULLS, pages, error="changed during")
                self.assertEqual(self.api.call_count, len(pages))

    def test_review_commit_changes_revision_and_identifies_stale_approval(self):
        review = dict(COMMENT, state="APPROVED")

        def api(host, path, auth, **params):
            if path.endswith("/pulls"):
                return [PR]
            if path.endswith("/reviews"):
                return [review]
            if path.endswith("check-runs"):
                return {"check_runs": [], "total_count": 0}
            if path.endswith("/pulls/1"):
                return PR
            return []

        revisions = set()
        for head, expected in (
            (None, "unknown"),
            ("a" * 40, "current"),
            ("c" * 40, "stale"),
            ("d" * 40, "stale"),
        ):
            if head:
                review["commit_id"] = head
            item = self.snapshot(PULLS, api)[0]
            entry = item["reviews"][0]
            self.assertEqual(entry["commit_id"], head)
            self.assertEqual(entry["head_status"], expected)
            revisions.add(item["revision"])
        self.assertEqual(len(revisions), 4)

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
            {"check_runs": [check], "total_count": 1},
            pr,
        ]
        item = self.snapshot(PULLS, pages)[0]
        self.assertTrue(item["incomplete"])
        self.assertEqual(len(item["files"][0]["patch"]), 4096)
        self.assertEqual(item["comments"][0]["path"], "demo")
        self.assertEqual(item["reviews"][0]["state"], "COMMENTED")
        self.assertEqual(self.snapshot(PULLS, pages)[0]["revision"], item["revision"])
        check["conclusion"] = "failure"
        self.assertNotEqual(self.snapshot(PULLS, pages)[0]["revision"], item["revision"])
        pages[6] = dict(pr, head={"sha": "c" * 40})
        pages.extend([*pages[1:6], pr])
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

    def jira_text(self, description, comment):
        fields = {
            "summary": "Example",
            "status": {"name": "Open"},
            "updated": ISSUE["updated_at"],
            "description": description,
            "comment": {
                "total": 1,
                "comments": [{"id": "1", "created": ISSUE["updated_at"], "body": comment}],
            },
        }
        return self.snapshot(
            JIRA,
            [
                {"accountId": "example"},
                {"key": "DEMO"},
                {"issues": [{"key": "DEMO-1", "fields": fields}], "isLast": True},
            ],
        )[0]

    def test_jira_rich_text_in_descriptions_and_comments(self):
        doc = {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "mention", "attrs": {"text": "@reader"}},
                        {
                            "type": "text",
                            "text": " specs",
                            "marks": [{"type": "link", "attrs": {"href": "https://example.org/specs"}}],
                        },
                        {"type": "hardBreak"},
                        {"type": "inlineCard", "attrs": {"url": "https://example.org/ticket"}},
                        {"type": "date", "attrs": {"timestamp": "1767225600000"}},
                        {"type": "status", "attrs": {"text": "Ready"}},
                    ],
                },
                {"type": "blockCard", "attrs": {"url": "https://example.org/board"}},
                {"type": "codeBlock", "content": [{"type": "text", "text": "sample <code>"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "After code"}]},
            ],
        }
        item = self.jira_text(doc, doc)
        self.assertFalse(item.get("incomplete"))
        for text in (item["body"], item["comments"][0]["body"]):
            for value in (
                "@reader",
                "specs",
                "https://example.org/specs",
                "https://example.org/ticket",
                "https://example.org/board",
                "2026-01-01",
                "Ready",
                "sample <code>",
                "After code",
            ):
                self.assertIn(value, text)
            self.assertIn("\nsample <code>\n", text)

    def test_jira_flags_unsupported_or_missing_evidence(self):
        for node in (
            {"type": "media", "attrs": {"id": "not-fetched"}},
            {"type": "futureNode"},
            {"type": "doc"},
            {"type": "text", "text": "broken mark", "marks": [None]},
            {"type": "inlineCard", "attrs": "broken"},
            None,
            {"type": "mention", "attrs": {}},
            {"type": "inlineCard", "attrs": {"data": {}}},
            {"type": "text", "text": "link", "marks": [{"type": "link"}]},
            {"type": "date", "attrs": {"timestamp": "bad"}},
        ):
            with self.subTest(node=node):
                doc = {
                    "type": "doc",
                    "content": [{"type": "text", "text": "before"}, node, {"type": "text", "text": "after"}],
                }
                for item in (self.jira_text(doc, "OK"), self.jira_text("OK", doc)):
                    self.assertTrue(item.get("incomplete"))
                    self.assertIn("before", item["body"] + item["comments"][0]["body"])
                    self.assertIn("after", item["body"] + item["comments"][0]["body"])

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

    def test_retry_after_distinguishes_secondary_rate_limit_from_permission_error(self):
        self.connection.side_effect = None
        response = self.connection.return_value.getresponse.return_value.__enter__.return_value
        response.status = 403
        headers = {"X-RateLimit-Remaining": "42", "Retry-After": "60"}
        response.getheader.side_effect = headers.get
        for reason in ("rate limit", "access denied"):
            with self.assertRaises(fetch.Problem) as exc:
                fetch.get("api.github.com", "/repos/example/sample/issues", KEY)
            self.assertIn(reason, exc.exception.error["reason"])
            headers.pop("Retry-After", None)
        response.read.assert_not_called()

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
