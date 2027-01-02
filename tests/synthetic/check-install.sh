#!/bin/bash
# Exercise the local setup without downloading anything or accessing a real vault.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/../.." && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/praxis-platform.XXXXXXXX")
trap 'rm -rf -- "${work:?}"' EXIT
export HOME="$work/test home"
vault="$HOME/Knowledge/Personal"
mkdir "$HOME"
cd "$root"
for arg in --check --invalid; do
  if ./install.sh --headless "$arg" >"$work/log" 2>&1; then
    echo "Unexpected success for $arg" >&2
    exit 1
  fi
  [[ ! -e "$HOME/Knowledge" && ! -e "$HOME/.local" ]]
done
if ./install.sh --headless --desktop >"$work/log" 2>&1; then
  echo "Conflicting modes were accepted" >&2
  exit 1
fi
./install/install-obsidian.sh --headless
board="$vault/Boards/example-task.canvas"
cmp examples/example-task.canvas "$board"
echo "My edits" > "$board"
./install/install-obsidian.sh --headless
./install/install-obsidian.sh --headless --check
[[ $(cat "$board") == 'My edits' && -d "$vault/Daily" ]]
# Verify the check path without using a real Docker daemon or pulling an image.
mkdir "$work/bin"
cat > "$work/bin/docker" <<'SH'
#!/bin/bash
case "$1" in
  compose) [[ "$2" == version ]] ;;
  run) [[ " $* " == *" --pull=never "* && " $* " == *" --network none "* ]] ;;
  *) exit 1 ;;
esac
SH
chmod +x "$work/bin/docker"
PATH="$work/bin:$PATH" ./install/install-dagu.sh --check
[[ ! -e "$HOME/.local" ]]
echo "PASS check-only mode, argument validation and headless vault setup"
