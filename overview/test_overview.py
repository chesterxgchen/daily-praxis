"""Offline coverage for the public HTTP boundary and private worker."""

import fcntl
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

from demo import fixture
import server
from worker import Refused, Worker


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.path = self.state / "overview.json"
        self.data = fixture("issues")
        self.save()
        self.worker = Worker("issues", self.state, demo=True)
        self.draft = dict(group="drafts", id="draft-1")
        self.ref = self.detail()["ref"]

    def save(self):
        self.path.write_text(json.dumps(self.data))

    def detail(self):
        return self.worker.handle(dict(op="detail", **self.draft))

    def decide(self, choice):
        return self.worker.handle(dict(op="decision", text=choice, ref=self.ref, **self.draft))

    def test_on_demand_evidence_and_failure_details(self):
        self.data.update(
            processed={"private": True},
            status="failed",
            error={"reason": "Login expired", "next": "Reconnect."},
        )
        self.save()
        summary = self.worker.handle({"op": "summary"})
        self.assertNotIn("processed", summary)
        self.assertNotIn("body", summary["items"][0])
        self.assertNotIn("text", summary["drafts"][0])
        self.assertFalse(summary["reviewable"])
        item = self.worker.handle(dict(op="detail", group="items", id="42"))
        self.assertEqual(item["record"]["comments"], self.data["items"][0]["comments"])
        assignment = self.worker.handle(dict(op="detail", group="assignment", id="issues"))
        self.assertNotIn("error", assignment)
        self.assertEqual(assignment["record"]["error"], self.data["error"])

    def test_journal_connection_is_closed_after_commit_and_rollback(self):
        with self.worker.transaction() as db:
            db.execute("INSERT INTO events VALUES ('x','owner','saved','t')")
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        with self.assertRaises(RuntimeError), self.worker.transaction() as db:
            db.execute("INSERT INTO events VALUES ('x','owner','discarded','t')")
            raise RuntimeError
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        with self.worker.transaction() as db:
            self.assertEqual(db.execute("SELECT text FROM events").fetchall(), [("saved",)])

    @patch("worker.subprocess.run")
    def test_item_change_blocks_old_question_before_reservation_or_provider(self, run):
        self.data.update(demo=False)
        self.save()
        budget = Mock()
        budget.used.return_value = 1
        worker = Worker("issues", self.state, budget=budget)
        item = dict(group="items", id="42")
        ref = worker.handle(dict(op="detail", **item))["ref"]
        original = self.data["items"][0].copy()
        for change in (dict(revision="r2"), dict(body="New unseen evidence")):
            self.data["items"][0] = dict(original, **change)
            self.save()
            with self.assertRaisesRegex(Refused, "changed"):
                worker.handle(dict(op="ask", ref=ref, text="What happened?", **item))
        budget.reserve.assert_not_called()
        run.assert_not_called()

    @patch("worker.subprocess.run")
    def test_new_revision_never_displays_or_sends_previous_thread(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "Private answer")
        self.data.update(demo=False)
        self.save()
        budget = Mock()
        budget.used.return_value = 1
        worker = Worker("issues", self.state, budget=budget)
        item = dict(group="items", id="42")
        ref = worker.handle(dict(op="detail", **item))["ref"]
        worker.handle(dict(op="ask", ref=ref, text="Earlier question", **item))
        self.assertEqual(len(worker.handle(dict(op="detail", **item))["history"]), 2)
        self.data["items"][0].update(revision="r2")
        self.save()
        latest = worker.handle(dict(op="detail", **item))
        self.assertNotEqual(ref, latest["ref"])
        self.assertEqual(latest["history"], [])
        worker.handle(dict(op="ask", ref=latest["ref"], text="Current question", **item))
        prompt = run.call_args.kwargs["input"]
        self.assertIn("Current question", prompt)
        self.assertNotIn("Earlier question", prompt)
        self.assertNotIn("Private answer", prompt)

    def test_budget_failure_between_polls_blocks_decisions_including_stale_buttons(self):
        self.data.update(demo=False)
        self.save()
        budget = Mock()
        budget.used.return_value = 0
        self.worker = Worker("issues", self.state, budget=budget)
        self.decide("Verified")
        for failure in (FileNotFoundError(), ValueError(), PermissionError()):
            with self.subTest(failure=type(failure).__name__):
                budget.used.side_effect = failure
                self.assertFalse(self.worker.summary()["reviewable"])
                for choice in ("Accepted", "Rejected", "Changes requested"):
                    with self.assertRaisesRegex(Refused, "budget"):
                        self.decide(choice)
                self.assertEqual(self.detail()["record"]["decision"], "Verified")
        budget.used.side_effect = None
        self.decide("Accepted")
        self.assertEqual(self.detail()["record"]["decision"], "Accepted")
        budget.reserve.assert_not_called()

    def test_missing_budget_keeps_diagnostics_without_enabling_a_call(self):
        self.data.update(
            demo=False,
            status="failed",
            calls=None,
            error={"reason": "Invalid budget", "next": "Check permissions."},
        )
        self.save()
        budget = Mock()
        worker = Worker("issues", self.state, budget=budget)
        summary = worker.handle(dict(op="summary"))
        self.assertIsNone(summary["calls"])
        self.assertEqual(summary["chat"], "disabled")
        self.assertEqual(summary["error"], self.data["error"])
        self.assertFalse(summary["reviewable"])
        with self.assertRaises(Refused):
            worker.handle(dict(op="ask", ref=self.ref, text="Any progress?", **self.draft))
        budget.reserve.assert_not_called()

    def test_session_links_survive_projection_including_failed_attempts(self):
        summary = self.worker.handle(dict(op="summary"))
        for session in summary["sessions"]:
            check = self.worker.handle(dict(op="detail", group="runs", id=session["run_id"]))["record"]
            self.assertEqual(session["status"], check["status"])
            if session["status"] == "failed":
                self.assertEqual(session["error"], check["error"])
        self.assertEqual({s["status"] for s in summary["sessions"]}, {"succeeded", "failed"})

    def test_verified_before_acceptance_and_one_final_decision(self):
        before = self.path.read_bytes()
        with self.assertRaises(Refused):
            self.decide("Accepted")
        self.decide("Verified")
        with self.assertRaises(Refused):
            self.decide("Verified")
        self.decide("Accepted")
        with self.assertRaises(Refused):
            self.decide("Rejected")
        self.worker = Worker("issues", self.state, demo=True)
        self.assertEqual(self.detail()["record"]["decision"], "Accepted")
        self.assertTrue(self.detail()["record"]["verified"])
        self.assertEqual(before, self.path.read_bytes())

    def test_version_change_invalidates_verification(self):
        self.decide("Verified")
        self.data["drafts"][0]["text"] = "Updated after verification"
        self.save()
        with self.assertRaises(Refused):
            self.decide("Accepted")
        self.assertFalse(self.detail()["record"]["verified"])
        self.assertIsNone(self.detail()["record"]["decision"])

    def test_reject_stale_changed_or_in_flight_snapshot(self):
        for mutation in (
            dict(status="running"),
            dict(status="failed"),
            dict(fetched_at="2020-01-01T00:00:00Z"),
        ):
            self.data = dict(fixture("issues"), **mutation)
            self.save()
            with self.assertRaises(Refused):
                self.decide("Verified")
        self.data = fixture("issues")
        self.save()
        with (self.state / ".worker.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaises(Refused):
                self.decide("Verified")
        self.data["items"][0]["revision"] = "r2"
        self.save()
        with self.assertRaises(Refused):
            self.decide("Verified")

    def test_demo_thread_is_private_and_retains_earlier_decision(self):
        self.decide("Verified")
        with patch("worker.subprocess.run") as run:
            for index in range(26):
                self.worker.handle(dict(op="ask", ref=self.ref, text=str(index), **self.draft))
            run.assert_not_called()
        self.assertTrue(self.detail()["record"]["verified"])
        self.assertIn("Demo reply", self.detail()["history"][-1][1])
        assignment = self.worker.handle(dict(op="detail", group="assignment", id="issues"))
        self.assertFalse(assignment["history"])

    @patch("worker.subprocess.run")
    def test_live_mode_shares_budget_and_suppresses_provider_errors(self, run):
        self.data.update(demo=False)
        self.save()
        budget = Mock()
        budget.used.return_value = 1
        budget.reserve.side_effect = [False, True, True]
        self.worker = Worker("issues", self.state, budget=budget, role="Use supplied evidence.")
        msg = dict(op="ask", text="What changed?", ref=self.ref, **self.draft)
        with self.assertRaisesRegex(Refused, "budget"):
            self.worker.handle(msg)
        run.assert_not_called()
        run.side_effect = [
            subprocess.CalledProcessError(1, "sensitive"),
            subprocess.CompletedProcess([], 0, "Answer"),
        ]
        with self.assertRaisesRegex(Refused, "No answer"):
            self.worker.handle(msg)
        self.worker.handle(msg)
        budget.reserve.assert_called_with(self.state, 8)
        self.assertEqual(run.call_args.args[0], ["praxis-agent"])
        self.assertIn("What changed?", run.call_args.kwargs["input"])
        self.assertEqual(self.detail()["history"][-1][1], "Answer")
        budget.used.side_effect = ValueError
        self.assertEqual(self.worker.summary()["chat"], "disabled")
        with self.assertRaises(Refused):
            self.worker.handle(msg)
        self.assertEqual(run.call_count, 2)

    def test_mismatch_and_disabled_chat(self):
        for worker in (Worker("other", self.state, demo=True), Worker("issues", self.state)):
            with self.assertRaises(Refused):
                worker.summary()
        self.data.update(demo=False)
        self.save()
        worker = Worker("issues", self.state)
        with self.assertRaises(Refused):
            worker.handle(dict(op="ask", text="Hello", ref=self.ref, **self.draft))
        self.path.unlink()
        with self.assertRaisesRegex(Refused, "No snapshot"):
            worker.summary()


class BoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = ThreadingHTTPServer(("127.0.0.1", 0), server.Server)
        cls.web.queues = ["issues"]
        cls.origin = "http://127.0.0.1:" + str(cls.web.server_port)
        cls.web.hosts = {cls.origin[7:]}
        cls.addClassCleanup(cls.web.server_close)
        thread = threading.Thread(target=cls.web.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.web.shutdown)

    def call(self, path="/api/action", payload=None, **headers):
        conn = HTTPConnection(*self.web.server_address, timeout=5)
        self.addCleanup(conn.close)
        if payload is None:
            conn.request("GET", path, headers=headers)
        else:
            defaults = {"Origin": self.origin, "Content-Type": "application/json", "X-Praxis": "local"}
            conn.request("POST", path, json.dumps(payload), headers=defaults | headers)
        response = conn.getresponse()
        response.read()
        return response

    def test_only_local_origin_and_static_allowlist(self):
        self.assertEqual(self.call("/worker.py").status, 404)
        self.assertEqual(self.call("/api/work", Host="example.org").status, 403)
        self.assertEqual(self.call("/api/work", Origin="https://example.org").status, 403)
        self.assertEqual(self.call("/api/work", **{"Sec-Fetch-Site": "cross-site"}).status, 403)
        page = self.call("/")
        self.assertEqual(page.status, 200)
        self.assertEqual(page.getheader("Cache-Control"), "no-store")
        self.assertIn("frame-ancestors 'none'", page.getheader("Content-Security-Policy"))

    @patch("server.request")
    def test_connection_check_is_explicit_local_and_fixed(self, request):
        with TemporaryDirectory() as tmp, patch.object(server, "PROBES", Path(tmp)):
            msg = dict(queue="issues", op="probe")
            self.assertEqual(self.call(payload=msg).status, 400)
            (Path(tmp) / "issues").mkdir()
            self.assertEqual(self.call(payload=msg, Origin="https://example.org").status, 403)
            self.assertEqual(self.call(payload=dict(msg, url="https://example.org")).status, 400)
            self.assertEqual(self.call(payload=dict(msg, queue="../other")).status, 400)
            request.assert_not_called()
            request.return_value = {}
            self.assertEqual(self.call("/api/work").status, 200)
            request.assert_called_once_with("issues", {"op": "summary"})
            request.reset_mock()
            request.return_value = {"message": "Connected."}
            self.assertEqual(self.call(payload=msg).status, 200)
            request.assert_called_once_with("issues", {"op": "probe"})

    @patch("server.request")
    def test_only_configured_queues_and_local_operations(self, request):
        msg = dict(queue="issues", op="detail", group="items", id="42")
        self.assertEqual(self.call(payload=msg, Origin="https://example.org").status, 403)
        self.assertEqual(self.call(payload=msg, **{"X-Praxis": ""}).status, 403)
        self.assertEqual(self.call(payload=dict(msg, queue="../other")).status, 400)
        self.assertEqual(self.call(payload=dict(msg, op="publish")).status, 400)
        request.assert_not_called()
        request.return_value = {"record": {"id": "42"}}
        self.assertEqual(self.call(payload=msg).status, 200)
        request.assert_called_once_with("issues", dict(op="detail", group="items", id="42"))
