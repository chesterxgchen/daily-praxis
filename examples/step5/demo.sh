#!/bin/bash
# One disposable connector → workflow → overview exercise. No live accounts.
set -euo pipefail
cd "$(dirname "$0")"
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --check ) ]]; then
  echo "Usage: $0 [--check]" >&2
  exit 2
fi
for component in connectors/fetch.py workflow/run.py overview/worker.py; do
  if [[ ! -f ../../$component ]]; then
    echo "Missing $component. For the standalone demo, see overview/README.md." >&2
    exit 1
  fi
done
project="praxis-step5-demo-$$-$RANDOM"
compose() { docker compose -p "$project" -f compose.yaml "$@"; }
cleanup() { compose down --volumes --remove-orphans --timeout 3; }
trap cleanup EXIT
trap 'exit 1' INT TERM HUP

fetch() { compose run --rm -T connector "/config/$1.json"; }
check_work() { compose run --rm -T workflow; }

fetch baseline
check_work
fetch changed
check_work
compose up -d --wait web
url="http://127.0.0.1:${OVERVIEW_PORT:-18765}"
verify() {
  curl --noproxy '*' -fsS "$url/api/work" | compose exec -T web python3 -c '
import json, sys
data = json.load(sys.stdin)["issues"]
assert data["demo"] and data["status"] == sys.argv[1], data["status"]
assert len(data["sessions"]) == len(data["drafts"]) == 1
item, draft = data["items"][0], data["drafts"][0]
assert item["id"] == draft["item_id"] == "42"
assert item["revision"] == draft["revision"] == "v2"
assert draft["session_ids"] == [data["sessions"][0]["id"]]
if data["status"] == "failed":
    assert "revision" in data["error"]["reason"] and data["error"]["next"] and not data["reviewable"]
else:
    assert draft["current"] and data["reviewable"]
' "$1"
}
verify ok
# Exercise a failed poll, then recover without generating a second draft.
echo "Expect a missing revision error during the next check."
if fetch invalid; then echo "Invalid fixture accepted" >&2; exit 1; fi
if check_work; then echo "Failed poll reported success" >&2; exit 1; fi
verify failed
# A manual connection check never clears a failed workflow or advances its checkpoint.
curl --noproxy '*' -fsS "$url/api/action" -H "Origin: $url" -H "X-Praxis: local" \
  -H 'Content-Type: application/json' -d '{"queue":"issues","op":"probe"}' | \
  grep -q 'Fixture validated locally'
verify failed
fetch changed
check_work
verify ok
echo "PASS one session and draft, failed poll, recovery without duplicate work"
if [[ ${1:-} != --check ]]; then
  echo "Open $url and inspect issue 42. Press Ctrl-C to stop and remove the demo."
  compose logs -f web
fi
