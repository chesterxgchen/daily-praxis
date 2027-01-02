#!/bin/bash
# Use the same command on a workstation and a headless server.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)/install
check=
for arg in "$@"; do
  case "$arg" in
    --check) check=--check ;;
    -h|--help) echo "Usage: $0 [--check] [--headless|--desktop]"; exit 0 ;;
  esac
done

"$here/install-obsidian.sh" "$@"
"$here/install-claude-mem.sh" ${check:+"$check"}
"$here/install-dagu.sh" ${check:+"$check"}
