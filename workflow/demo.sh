#!/bin/bash
# A disposable, offline Dagu exercise with no provider credentials.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
docker run --rm -i --pull never --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp:mode=1777 \
  --mount "type=bind,src=$here,dst=/workflow,readonly" \
  -e HOME=/tmp -e DAGU_HOME=/tmp/dagu -e DAGU_AUTH_MODE=builtin \
  "${PRAXIS_IMAGE_REPOSITORY:-daily-praxis}:scheduler" bash -se <<'DEMO'
dagu validate /workflow/demo.yaml
for revision in first revised revised; do
  cat > /tmp/source.json <<JSON
{"schema":1,"queue":"example","source":"fixture","fetched_at":"$(date -u +%FT%TZ)",
 "items":[{"id":"42","title":"Example request","revision":"$revision"}]}
JSON
  dagu start -q /workflow/demo.yaml
done
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path("/tmp/state/overview.json").read_bytes())
for run in data["runs"]:
    print("DEMO ·", run["summary"])
assert data["demo"] and len(data["runs"]) == 3 and data["calls"] == 1
assert len({run["dagu_id"] for run in data["runs"]}) == 3
assert len(data["drafts"]) == 1 and data["drafts"][0]["revision"] == "revised"
print("PASS · One draft for the changed item. No model or external service contacted.")
PY
DEMO
