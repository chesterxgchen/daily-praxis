#!/bin/bash
# Run two independent Compose projects with fake clients and no network.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
example="$here/../../examples/local"
work=$(mktemp -d "${TMPDIR:-/tmp}/praxis-agents-XXXXXXXX")
suffix=$(basename "$work" | tr '[:upper:]' '[:lower:]')
compose() {
  docker compose -p "daily-praxis-agent-${PWD##*/}" -f compose.yaml -f compose.agent.yaml "$@"
}
cleanup() {
  for client in codex claude; do
    if [[ -f "$work/$client-$suffix/compose.agent.yaml" ]]; then
      (cd "$work/$client-$suffix" && PRAXIS_AGENT=$client compose down -v --timeout 10) || true
    fi
  done
  rm -rf -- "${work:?}"
}
trap cleanup EXIT
docker run --rm -i --read-only --network none --pull=never --tmpfs /tmp:mode=1777 \
  "${PRAXIS_IMAGE_REPOSITORY:-daily-praxis}:codex" python3 -B - <"$here/check-codex-auth.py"
export PRAXIS_UID PRAXIS_GID
PRAXIS_UID=$(id -u)
PRAXIS_GID=$(id -g)
reject() {
  if "$@" >"$work/out" 2>"$work/err"; then
    echo "Unexpected success for $*" >&2
    exit 1
  fi
  if grep -Eq 'fixture-|private diagnostic|partial answer' "$work/out" "$work/err"; then
    echo "Leaked client diagnostics." >&2
    exit 1
  fi
}

check_source_paths() {
  local folder alias
  for folder in state roles dags; do
    mkdir -p "$folder/nested"
    echo fixture-codex >"$folder/nested/key"
    ln -s "$PWD/$folder" "alias-$folder"
    for alias in "$folder" "alias-$folder" "$(echo "$folder" | tr '[:lower:]' '[:upper:]')"; do
      [[ -d $alias ]] || continue  # Uppercase aliases only exist on case-insensitive hosts.
      printf '%s\n' codex-key "$PWD/$alias/nested/key" >secrets/credential
      reject ./praxis check
      grep -q "outside the worker" "$work/err"
    done
    mv "$folder/nested/key" "saved-$folder"
  done
  mkdir "$work/cli-home"
  echo fixture-codex >"$work/cli-home/key"
  printf '%s\n' codex-key "$work/cli-home/key" >secrets/credential
  reject env CODEX_HOME="$work/cli-home" ./praxis check
  grep -q "dedicated private directory" "$work/err"
  mv secrets/credential saved-credential
  echo "PASS rejected worker mounts, aliases and CLI home"
}

for client in codex claude; do
  mkdir "$work/$client-$suffix"
  cd "$work/$client-$suffix"
  mkdir dags roles secrets
  cp "$example/compose.yaml" "$example/praxis" .
  cp "$example/roles/example.md" roles/
  cp "$here/fake-agent.py" ./fake
  chmod +x fake
  # Never mount real credentials or send the test prompt to a provider.
  sed -e 's/network_mode: bridge/network_mode: none/' \
      -e "/channel:.*:ro$/a\\
      - ./fake:/usr/local/bin/$client:ro" "$example/compose.agent.yaml" >compose.agent.yaml
  [[ $(grep -c 'network_mode: none$' compose.agent.yaml) == 2 ]]
  grep -qF "./fake:/usr/local/bin/$client:ro" compose.agent.yaml
  cat > dags/answer.yaml <<'YAML'
working_dir: ..
timeout_sec: 30
steps:
  - id: reply
    run: praxis-agent --timeout 15 < roles/example.md
YAML
  printf 'unknown\n' >client
  reject ./praxis check
  echo "$client" >client
  if [[ $client == codex ]]; then check_source_paths; fi
  reject ./praxis check
  echo fixture-codex >secrets/codex.key
  echo fixture-claude >secrets/claude.key
  mv "secrets/$client.key" saved.key
  ln -s ../saved.key "secrets/$client.key"
  reject ./praxis check
  mv "secrets/$client.key" invalid-link
  mv saved.key "secrets/$client.key"
  chmod 0644 "secrets/$client.key"
  reject ./praxis check
  chmod 0600 "secrets/$client.key"

  # Let Dagu discover both workflow extensions and exclude its test files.
  mv dags/answer.yaml dags/answer.yml
  ./praxis check
  mv dags/answer.yml dags/answer.yaml
  printf 'steps: [\n' >dags/broken.yml
  reject ./praxis start
  grep -qF 'broken.yml' "$work/out" "$work/err"
  mv dags/broken.yml dags/answer.test.yaml
  ./praxis check
  echo "PASS $client workflow discovery and invalid workflow rejection"

  [[ $(echo 'input with $ and *' | ./praxis ask) == "$client reply" ]]
  [[ $(./praxis ask <<<echo-key) == "echo [REDACTED] end" ]]
  reject ./praxis ask --timeout 0 <<<test
  grep -qF -- '--timeout must be a positive' "$work/err"
  reject ./praxis ask --timeout 1 <<<slow
  grep -qF 'Agent timed out after 1s.' "$work/err"
  echo "PASS $client rejects an invalid timeout and stops a slow request"
  reject ./praxis ask </dev/null
  reject ./praxis ask <<<fail
  reject ./praxis ask <<<missing
  if [[ $client == claude ]]; then reject ./praxis ask <<<invalid; fi
  ./praxis start
  PRAXIS_AGENT=$client compose exec -T scheduler dagu start dags/answer.yaml
  echo "PASS $client dispatch, private key, error handling and Dagu run"
done

for client in codex claude; do
  cd "$work/$client-$suffix"
  ./praxis status | grep -q 'answer'
  mv client old-client
  ./praxis stop
  mv old-client client
  ./praxis start
  PRAXIS_AGENT=$client compose exec -T scheduler dagu history answer --format json | \
    grep -q 'succeeded'
  echo "PASS $client kept its history across a restart"
done

# Keep the scheduler running across updates, including atomic replacements.
run_agent() {
  PRAXIS_AGENT=$client compose exec -T scheduler praxis-agent "$@"
}
write_login() {
  local access="fixture-login-$1" account="${2:-test-account}"
  # JWT payloads carry only an expiry in 2100 or 1970. Claude uses milliseconds.
  local payload=eyJleHAiOjQxMDI0NDQ4MDB9 expiry=4102444800000
  if [[ $1 == expired ]]; then payload=eyJleHAiOjF9; expiry=1000; fi
  if [[ $client == codex ]]; then
    cat >secrets/new <<JSON
{"auth_mode":"chatgpt","tokens":{"account_id":"$account","access_token":"test.$payload.$access",
"id_token":"fixture-id","refresh_token":"fixture-refresh"}}
JSON
  else
    cat >secrets/new <<JSON
{"claudeAiOauth":{"accessToken":"$access","expiresAt":$expiry,"refreshToken":"fixture-refresh"}}
JSON
  fi
  mv secrets/new "secrets/login file"
}
check_log_redaction() {
  local pid i expected="echo [REDACTED] end"
  if [[ $client == codex ]]; then expected="echo [REDACTED] [REDACTED] [REDACTED] end"; fi
  write_login echo
  echo login-echo >roles/echo
  cat >dags/redaction.yaml <<'YAML'
working_dir: ..
steps:
  - id: echo
    run: praxis-agent < roles/echo
YAML
  compose exec -T scheduler dagu start dags/redaction.yaml >"$work/out" 2>"$work/err" &
  pid=$!
  for i in {1..100}; do
    if [[ -f state/echo-started ]]; then break; fi
    sleep 0.1
  done
  write_login renewed
  touch state/echo-resume
  wait "$pid"
  [[ -f state/echo-started ]]
  grep -rFq --include='*.out' "$expected" state/dagu/logs/redaction
  if grep -rEq 'fixture-login-echo|fixture-id|test-account' state/dagu/logs/redaction "$work/out" "$work/err"; then
    echo "Credential reached the workflow logs" >&2
    exit 1
  fi
  echo "PASS $client redacted the original credential after in-flight rotation"
}
check_cancellation() {
  # Hold the login constant while exercising three independent cancellation paths.
  write_login cancellation
  run_agent --check >/dev/null
  echo login-deadline >roles/slow
  cat >dags/cancel.yaml <<'YAML'
working_dir: ..
timeout_sec: 2
steps:
  - id: cancel
    run: praxis-agent --timeout 30 < roles/slow
YAML
  reject compose exec -T scheduler dagu start dags/cancel.yaml
  grep -q 'deadline exceeded' "$work/err" "$work/out"
  [[ -f state/login-deadline ]]
  compose exec -T scheduler bash -ec '
    for i in {1..30}; do
      if ! compgen -G "/tmp/praxis-*" >/dev/null; then exit 0; fi
      sleep 0.1
    done
    exit 1
  '
  echo "PASS Dagu timeout removed the temporary Codex login"

  check_ask_cancellation interrupt 130
  check_ask_cancellation terminate 143
}
check_ask_cancellation() {
  local mode=$1 expected=$2 pid project label i start status=0 containers volumes
  set -m
  ./praxis ask <<<"login-$mode" >"$work/out" 2>"$work/err" &
  pid=$!
  for i in {1..150}; do
    kill -0 "$pid" 2>/dev/null || { echo "ask exited before $mode" >&2; exit 1; }
    if [[ -f state/login-$mode ]]; then break; fi
    sleep 0.1
  done
  project="daily-praxis-probe-${PWD##*/}-$pid"
  label="label=com.docker.compose.project=$project"
  start=$SECONDS
  if [[ $mode == interrupt ]]; then
    kill -INT -- "-$pid"  # Terminal Ctrl-C reaches the entire process group.
  else
    kill -TERM "$pid"    # A supervisor can stop just the launcher.
  fi
  wait "$pid" || status=$?
  set +m
  containers=$(docker container ls -aq --filter "$label")
  volumes=$(docker volume ls -q --filter "$label")
  if [[ -n $containers || -n $volumes ]]; then
    echo "Leftover containers or volumes after $mode" >&2
    docker compose -p "$project" -f compose.yaml -f compose.agent.yaml down --remove-orphans -v --timeout 3
    exit 1
  fi
  [[ -f state/login-$mode && $status == "$expected" ]]
  (( SECONDS - start < 15 ))  # The fake client sleeps for 60 seconds.
  run_agent --check >/dev/null
  echo "PASS ask cleanup ($mode) removed its containers and volume and kept the scheduler running"
}
for client in codex claude; do
  cd "$work/$client-$suffix"
  echo "fixture-$client-new" >secrets/new
  mv secrets/new "secrets/$client.key"
  [[ $(run_agent <<<rotated) == "$client reply" ]]
  chmod 0644 "secrets/$client.key"
  reject run_agent --check
  grep -q 'mode 0600' "$work/err"
  chmod 0600 "secrets/$client.key"
  echo "fixture-$client-new" >secrets/alternative
  ln -s alternative secrets/new
  mv secrets/new "secrets/$client.key"
  reject run_agent --check
  ln secrets/alternative secrets/new
  mv secrets/new "secrets/$client.key"
  reject run_agent --check
  echo "fixture-$client-new" >secrets/new
  mv secrets/new "secrets/$client.key"
  [[ $(run_agent <<<rotated) == "$client reply" ]]
  echo "PASS $client rotation rejects symbolic links, hard links and unsafe permissions, then recovers"
  ./praxis stop
  write_login one
  printf '%s\n' "$client-login" "$PWD/secrets/login file" >secrets/credential
  if [[ $client == codex ]]; then
    reject ./praxis check
    echo test-account >>secrets/credential
  fi
  ./praxis start
  [[ $(run_agent <<<login-one) == "$client reply" ]]
  write_login two
  [[ $(run_agent <<<login-two) == "$client reply" ]]
  write_login expired
  reject run_agent --check
  grep -q 'Login expired' "$work/err"
  if [[ $client == codex ]]; then
    write_login wrong other-account
    reject run_agent --check
    grep -q 'account changed' "$work/err"
  fi
  echo '{"fixture-invalid":true}' >"secrets/login file"
  reject run_agent --check
  grep -q 'Invalid credential' "$work/err"
  PRAXIS_AGENT=$client check_log_redaction
  [[ $(run_agent <<<login-renewed) == "$client reply" ]]
  PRAXIS_AGENT=$client compose exec -T scheduler bash -ec '! compgen -G "/tmp/praxis-*"'
  echo "PASS $client login rotation, expiry, validation, renewal and cleanup"
  if [[ $client == codex ]]; then PRAXIS_AGENT=codex check_cancellation; fi
done

client=claude
cd "$work/$client-$suffix"
./praxis stop
mkdir "$work/shared"
echo fixture-login-opaque >"$work/shared/token"
printf '%s\n' claude-oauth "$work/shared/token" >secrets/credential
./praxis start
[[ $(run_agent <<<login-opaque) == "claude reply" ]]
echo fixture-login-replaced >"$work/shared/new"
mv "$work/shared/new" "$work/shared/token"
[[ $(run_agent <<<login-replaced) == "claude reply" ]]
printf '%s\n' codex-key "$work/shared/token" >secrets/credential
reject ./praxis check
echo "PASS shared Claude OAuth file rotation and cross-client rejection"
