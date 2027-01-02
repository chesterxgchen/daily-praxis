"""Suggest a reviewer from a local snapshot. No credentials, model or external writes."""

import argparse
import json
from pathlib import Path


def suggest(settings, item):
    labels = item.get("labels", [])
    if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
        raise ValueError("Invalid labels")
    rules = settings["reviewer_by_label"]
    matches = {rules[label] for label in labels if label in rules}
    if item.get("incomplete") or len(matches) != 1:
        return settings["fallback"]
    return matches.pop()


def preview(settings, snapshot):
    if not isinstance(settings, dict) or set(settings) != {"queue", "reviewer_by_label", "fallback"}:
        raise ValueError("Unexpected settings")
    rules = settings["reviewer_by_label"]
    if not isinstance(rules, dict) or not all(
        isinstance(value, str) and value.strip()
        for value in [settings["queue"], settings["fallback"], *rules.values()]
    ):
        raise ValueError("Invalid routing rules")
    if (
        not isinstance(snapshot, dict)
        or settings["queue"] != snapshot.get("queue")
        or "error" in snapshot
        or not isinstance(snapshot.get("items"), list)
    ):
        raise ValueError("Use a successful snapshot from the configured queue")
    results = []
    for item in snapshot["items"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise ValueError("Missing item ID")
        results.append({"id": item["id"], "suggested_reviewer": suggest(settings, item)})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("settings", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        settings = json.loads(args.settings.read_bytes())
        snapshot = json.loads(args.snapshot.read_bytes())
        results = preview(settings, snapshot)
    except (OSError, ValueError):
        parser.error("Check the routing settings and supply a successful snapshot from the configured queue.")
    for result in results:
        print(json.dumps(result))


if __name__ == "__main__":
    main()
