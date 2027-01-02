#!/bin/bash
# Exercise the local setup without downloading anything or accessing a real vault.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/../.." && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/praxis-platform.XXXXXXXX")
trap 'rm -rf -- "${work:?}"' EXIT
export HOME="$work/test home"
vault="$HOME/Knowledge/Personal"
bin="$work/bin"
mkdir "$HOME" "$bin"
cd "$root"

# Use a restricted PATH so even a host with Docker can test a missing CLI.
for tool in dirname uname mkdir cp; do
  ln -s "$(command -v "$tool")" "$bin/$tool"
done
expect_failure() {
  local expected=$1
  shift
  if PATH="$bin" ./install.sh "$@" >"$work/log" 2>&1; then
    echo "Unexpected success for $*" >&2
    exit 1
  fi
  grep -qF "$expected" "$work/log" || { cat "$work/log" >&2; exit 1; }
  [[ ! -e "$HOME/Knowledge" && ! -e "$HOME/.local" ]]
}
PATH="$bin" ./install.sh --help > "$work/log"
grep -q 'Usage:' "$work/log"
expect_failure 'Usage:' --invalid
expect_failure 'Usage:' --headless --desktop
if ./install/install-dagu.sh --check unknown >"$work/log" 2>&1; then
  echo "Accepted an unknown image target" >&2
  exit 1
fi
grep -q 'Usage:' "$work/log"
expect_failure 'Docker CLI' --headless

# Simulate unavailable Compose, a stopped engine and a successful offline check.
cat > "$bin/docker" <<'STUB'
#!/bin/bash
case "$1" in
  compose) [[ "$2" == version && $DOCKER_FAILURE != compose ]] ;;
  info) [[ $DOCKER_FAILURE != engine ]] ;;
  run) [[ " $* " == *" --pull=never "* && " $* " == *" --network none "* ]] ;;
  *) exit 1 ;;
esac
STUB
chmod +x "$bin/docker"
DOCKER_FAILURE=compose expect_failure 'Compose v2' --headless
DOCKER_FAILURE=engine expect_failure 'Docker engine' --headless
expect_failure 'Missing directory' --headless --check
echo "PASS argument validation and Docker preflight before host changes"

./install/install-obsidian.sh --headless
board="$vault/Boards/example-task.canvas"
cmp examples/example-task.canvas "$board"
echo "My edits" > "$board"
./install/install-obsidian.sh --headless
./install/install-obsidian.sh --headless --check
[[ $(cat "$board") == 'My edits' && -d "$vault/Daily" ]]
[[ ! -e "$HOME/.local" ]]
echo "PASS headless vault setup and preservation of existing boards"

# Exercise the Linux desktop branch on either OS. Keep the real PATH out.
mkdir "$work/linux"
cat > "$work/linux/uname" <<'STUB'
#!/bin/bash
case "$1" in
  -s) echo Linux ;;
  -m) echo x86_64 ;;
esac
STUB
chmod +x "$work/linux/uname"
printf '%s\n' '#!/bin/bash' 'exit 1' > "$work/launcher"
chmod +x "$work/launcher"
for kind in symlink executable; do
  export HOME="$work/$kind"
  mkdir -p "$HOME/.local/bin"
  app="$HOME/.local/bin/obsidian"
  if [[ $kind == symlink ]]; then
    ln -s "$work/launcher" "$app"
  else
    cp "$work/launcher" "$app"
  fi
  PATH="$work/linux:$HOME/.local/bin:$bin" ./install/install-obsidian.sh --desktop
  # The local launcher also works when the directory is absent from PATH.
  DISPLAY=:0 PATH="$work/linux:$bin" ./install/install-obsidian.sh --check
  cmp "$work/launcher" "$app"
  if [[ $kind == symlink ]]; then [[ -L $app ]]; fi
  cmp examples/example-task.canvas "$HOME/Knowledge/Personal/Boards/example-task.canvas"
done
# A dangling link is not a launcher and must never become a download target.
export HOME="$work/dangling"
mkdir -p "$HOME/.local/bin"
ln -s "$HOME/missing" "$HOME/.local/bin/obsidian"
if PATH="$work/linux:$bin" ./install/install-obsidian.sh --desktop >"$work/log" 2>&1; then
  echo "Accepted a dangling Obsidian symlink" >&2
  exit 1
fi
grep -qF "Unsafe destination" "$work/log"
[[ -L "$HOME/.local/bin/obsidian" && ! -e "$HOME/missing" ]]
echo "PASS existing Linux launchers preserved and dangling symlink rejected"
