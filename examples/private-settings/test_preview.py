"""Exercise the routing example offline with fictional records."""

import json
from pathlib import Path
import unittest

from preview import preview


HERE = Path(__file__).resolve().parent


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads((HERE / "settings.example.json").read_bytes())
        self.snapshot = json.loads((HERE / "fixture.json").read_bytes())

    def test_documented_suggestions_exclude_source_text(self):
        self.assertEqual(
            preview(self.settings, self.snapshot),
            [
                {"id": "41", "suggested_reviewer": "docs-reviewer"},
                {"id": "42", "suggested_reviewer": "design-reviewer"},
                {"id": "43", "suggested_reviewer": "triage"},
                {"id": "44", "suggested_reviewer": "triage"},
            ],
        )

    def test_incomplete_item_falls_back_even_with_one_match(self):
        self.snapshot["items"][0]["incomplete"] = True
        self.assertEqual(preview(self.settings, self.snapshot)[0]["suggested_reviewer"], "triage")

    def test_failed_or_wrong_queue_rejected_even_with_items(self):
        for change in ({"queue": "other"}, {"error": {"reason": "unavailable"}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                preview(self.settings, {**self.snapshot, **change})

    def test_unexpected_settings_and_malformed_labels_rejected(self):
        with self.assertRaises(ValueError):
            preview({**self.settings, "password": "unused"}, self.snapshot)
        self.snapshot["items"][-1]["labels"] = "documentation"
        with self.assertRaises(ValueError):
            preview(self.settings, self.snapshot)
