#!/bin/bash
# Run only on request. Exercise a single missed slot in a disposable home.
set -euo pipefail
[[ $# -eq 0 ]] || { echo "Usage: $0" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
"$here/../../install/install-dagu.sh" --check scheduler
example=(docker compose -f "$here/../../examples/local/compose.yaml"
  run --rm -T --user "$(id -u):$(id -g)" scheduler)
# Check the container timezone after Compose applies its default.
# shellcheck disable=SC2016
TZ="" "${example[@]}" bash -ec '[[ ${TZ:-} == America/Los_Angeles ]]'
echo "PASS example defaults to Pacific time."

# Phoenix is UTC-7 year-round. The slot below would be 15 hours old in UTC,
# outside the catch-up window, so a scheduler ignoring TZ will fail this check.
TZ=America/Phoenix "${example[@]}" bash -s <<'CONTAINER'
set -euo pipefail
[[ ${TZ:-} == America/Phoenix ]] || { echo "Compose did not pass TZ to the scheduler." >&2; exit 1; }
bin=/usr/local/bin/dagu

umask 077
work=$(mktemp -d "${TMPDIR:-/tmp}/daily-praxis-dagu.XXXXXXXX")
pid=
stop_scheduler() {
  if [[ -n "$pid" ]]; then
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" || true
    pid=
  fi
}
cleanup() {
  stop_scheduler
  rm -rf -- "${work:?}"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

cd "$work"
mkdir -p home/.dagu/dags tmp
# A fresh environment isolates credentials, contexts and Dagu path overrides.
dagu=(/usr/bin/env -i TZ="$TZ" HOME="$work/home" DAGU_HOME="$work/home/.dagu" TMPDIR="$work/tmp" PATH=/usr/local/bin:/usr/bin:/bin "$bin")
cat > home/.dagu/config.yaml <<'YAML'
host: "127.0.0.1"
check_updates: false
auth:
  mode: builtin
scheduler:
  port: 0
YAML

# One local slot eight hours ago, outside the release's generated six-hour default.
slot=$(python3 - <<'PYTHON'
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

local_time = datetime.now(ZoneInfo("America/Phoenix"))
print((local_time - timedelta(hours=8)).strftime("%M %H * * *"))
PYTHON
)
cat > home/.dagu/dags/marker.yaml <<YAML
schedule: "$slot"
catchup_window: 12h
working_dir: .
timeout_sec: 10
steps:
  - id: mark
    run: /usr/bin/touch marker.done
YAML
"${dagu[@]}" validate home/.dagu/dags/marker.yaml
"${dagu[@]}" scheduler >scheduler.log 2>&1 &
pid=$!
# The marker can appear before the run has been committed to history.
run_status() {
  "${dagu[@]}" history "$1" --format json | python3 -c 'import json, sys; rows = json.load(sys.stdin); print(rows[0]["status"] if rows else "")'
}
status=
for ((i=0; i<30; i++)); do
  kill -0 "$pid" 2>/dev/null || break
  if [[ -f home/.dagu/dags/marker.done ]]; then
    status=$(run_status marker)
    [[ "$status" != succeeded ]] || break
  fi
  sleep 1
done
stop_scheduler
if [[ "$status" != succeeded ]]; then
  tail -20 scheduler.log >&2
  exit 1
fi
echo "PASS scheduler caught up one missed local slot and recorded success."

cat > home/.dagu/dags/failure.yaml <<'YAML'
steps:
  - id: fail
    run: /usr/bin/false
YAML
if "${dagu[@]}" start -q home/.dagu/dags/failure.yaml; then
  echo "Dagu returned success for a failing step." >&2
  exit 1
fi
if [[ $(run_status failure) != failed ]]; then
  echo "Missing failed run in Dagu history." >&2
  exit 1
fi
echo "PASS failed step returned an error and recorded failure."
CONTAINER
