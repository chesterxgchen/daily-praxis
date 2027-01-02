#!/bin/bash
# Build and verify the scheduler and independent agent images. No schedules start.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
source "$here/common.sh"
targets=(scheduler codex claude)
check=false
if [[ ${1:-} == --check ]]; then check=true; shift; fi
case "$#:${1:-}" in
  0:) ;;
  1:scheduler) targets=(scheduler) ;;
  1:codex|1:claude) targets=(scheduler "$1") ;;
  *) fail "Usage: $0 [--check] [scheduler|codex|claude]" ;;
esac
command -v docker >/dev/null || fail "Install the Docker CLI with Compose v2."
docker compose version >/dev/null 2>&1 || fail "Install Docker Compose v2."
docker info >/dev/null 2>&1 || fail "Cannot reach the Docker engine. Check that it is running and accessible."
repo=${PRAXIS_IMAGE_REPOSITORY:-daily-praxis}
for target in "${targets[@]}"; do
  image="$repo:$target"
  if [[ $check == false ]]; then
    tags=(-t "$image")
    # Existing deployments use :local for the Codex image.
    if [[ $target == codex ]]; then tags+=(-t "$repo:local"); fi
    docker build --target "$target" "${tags[@]}" "$here/../container"
  fi
  docker run --rm --pull=never --network none --read-only --tmpfs /tmp:mode=1777 \
    --tmpfs /home/praxis:uid=1000,gid=1000,mode=0700 "$image" \
    bash -e -o pipefail -c '
      [[ $(id -u) != 0 && $(dagu version) == 2.32.2 ]]
      [[ -r /usr/local/bin/praxis_credentials.py ]] || {
        echo "Missing credential helper. Rebuild the images with ./install/install-dagu.sh." >&2
        exit 1
      }
      gh --version | head -1
      python3 --version
      case "$1" in
        scheduler) [[ -z $(command -v praxis-agent) ]] ;;
        codex) [[ $(codex --version) == "codex-cli 0.180.0" ]] ;;
        claude) [[ $(claude --version) == "2.1.358 (Claude Code)" ]] ;;
      esac
      for client in codex claude; do
        if [[ $1 != "$client" ]] && command -v "$client"; then exit 1; fi
      done
      if [[ $1 != scheduler ]]; then praxis-agent --help >/dev/null; fi
    ' check "$target"
  echo "Checked image · $image"
done
