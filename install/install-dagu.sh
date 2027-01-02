#!/bin/bash
# Build the same Linux scheduler image on every host. Never start a live schedule.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
source "$here/common.sh"
[[ $# -eq 0 || ( $# -eq 1 && $1 == --check ) ]] || fail "Usage: $0 [--check]"
command -v docker >/dev/null || fail "Install the Docker CLI with Compose v2."
docker compose version >/dev/null 2>&1 || fail "Install Docker Compose v2."
docker info >/dev/null 2>&1 || fail "Cannot reach the Docker engine. Check that it is running and accessible."
image=daily-praxis:local
if [[ $# -eq 0 ]]; then
  docker build -t "$image" "$here/../container"
fi
docker run --rm --pull=never --network none --read-only --tmpfs /tmp:mode=1777 \
  --tmpfs /home/praxis:uid=1000,gid=1000,mode=0700 "$image" \
  bash -ec '
    [[ $(id -u) != 0 ]]
    [[ $(dagu version) == 2.32.2 ]]
    version=$(codex --version)
    [[ $version == "codex-cli 0.180.0" ]]
    gh --version | head -1
    python3 --version
    echo "Dagu $(dagu version) · $version"
  '
echo "Checked scheduler image · $image"
