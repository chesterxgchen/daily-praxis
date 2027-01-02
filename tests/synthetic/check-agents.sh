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
      (cd "$work/$client-$suffix" && PRAXIS_AGENT=$client compose down --timeout 10) || true
    fi
  done
  rm -rf -- "${work:?}"
}
trap cleanup EXIT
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
      -e "/^    volumes:/a\\
      - ./fake:/usr/local/bin/$client:ro" "$example/compose.agent.yaml" >compose.agent.yaml
  grep -q 'network_mode: none' compose.agent.yaml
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
