"""Offline connection checks. No source URLs, tokens or response data reach the UI."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fetch
import probe


class ProbeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "source.json"
        self.config = dict(queue="example", source="github-issues", repository="example/sample")
        self.install()

        credentials = patch.object(fetch, "credential", return_value="synthetic")
        self.credential = credentials.start()
        self.addCleanup(credentials.stop)
        network = patch.object(fetch, "get", return_value=[])
        self.get = network.start()
        self.addCleanup(network.stop)

    def install(self, **changes):
        replacement = self.path.with_suffix(".new")
        replacement.write_text(json.dumps(self.config | changes))
        replacement.replace(self.path)

    def test_github_listing_only_and_atomic_rotation(self):
        for kind, path in [("github-issues", "issues"), ("github-prs", "pulls")]:
            self.install(source=kind)
            self.credential.return_value = "new-" + kind
            self.get.return_value = [{"body": "hidden"}]
            result = probe.check(self.path, "example")
            self.assertIn("message", result)
            self.assertNotIn("hidden", str(result))
            self.get.assert_called_once_with(
                "api.github.com",
                "/repos/example/sample/" + path,
                "Bearer new-" + kind,
                state="open",
                per_page=1,
            )
            self.get.reset_mock()
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_jira_requires_identity_project_and_minimal_search(self):
        self.install(source="jira", site="example.atlassian.net", project="DEMO")
        self.get.side_effect = [{}, {"accountId": "hidden"}, {"key": "DEMO"}, {"issues": []}]
        self.assertIn("identify", probe.check(self.path, "example")["error"])
        self.assertIn("message", probe.check(self.path, "example"))
        self.assertEqual(self.get.call_count, 4)
        self.assertEqual(self.get.call_args.kwargs["maxResults"], 1)
        self.assertEqual(self.get.call_args.kwargs["fields"], "key")

    def test_fixture_and_wrong_queue_do_not_read_credentials(self):
        self.assertIn("error", probe.check(self.path, "other"))
        self.install(source="fixture", items=[])
        self.assertIn("Fixture", probe.check(self.path, "example")["message"])
        self.install(source="fixture", items=[{"id": "hidden"}])
        self.assertIn("revision", probe.check(self.path, "example")["error"])
        self.credential.assert_not_called()
        self.get.assert_not_called()

    def test_diagnostics_exclude_private_data(self):
        self.get.side_effect = fetch.http_failure(401)
        self.assertIn("401", probe.check(self.path, "example")["error"])
        self.get.side_effect = ValueError("hidden")
        result = probe.check(self.path, "example")
        self.assertIn("error", result)
        self.assertNotIn("hidden", str(result))
        self.assertNotIn("synthetic", str(result))
        self.path.unlink()
        self.assertIn("error", probe.check(self.path, "example"))
