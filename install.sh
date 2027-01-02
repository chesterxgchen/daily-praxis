#!/bin/bash
# Use the same command on a workstation and a headless server.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)/install
usage() { echo "Usage: $0 [--check] [--headless|--desktop]"; }
check=
mode=
for arg in "$@"; do
  case "$arg" in
    --check) check=--check ;;
    --desktop|--headless)
      [[ -z $mode ]] || { usage >&2; exit 2; }
      mode=$arg ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

# Check the Docker prerequisites before installing anything on the host.
"$here/install-dagu.sh" ${check:+"$check"}
"$here/install-obsidian.sh" "$@"
"$here/install-claude-mem.sh" ${check:+"$check"}
