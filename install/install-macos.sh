#!/bin/bash
# Install the local Daily Praxis tools, or check them without installing.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
case "${1:-}" in
  ""|--check) ;;
  *) echo "Usage: $0 [--check]" >&2; exit 2 ;;
esac
[[ $# -le 1 && $(uname -s) == Darwin && $(uname -m) == arm64 && $EUID != 0 ]] ||
  { echo "Run as the Mac user in an Apple Silicon shell." >&2; exit 1; }

"$here/install-obsidian.sh" "$@"
"$here/install-claude-mem.sh" "$@"
"$here/install-dagu.sh" "$@"
