#!/bin/bash
# Obsidian Desktop includes Canvas, Graph view and Backlinks.
set -euo pipefail
fail() { echo "$*" >&2; exit 1; }
[[ $(uname -s) == Darwin && $EUID != 0 ]] || fail "Run as the Mac user."
[[ $# -eq 0 || ( $# -eq 1 && $1 == --check ) ]] || fail "Usage: $0 [--check]"
here=$(cd "$(dirname "$0")" && pwd)
app=/Applications/Obsidian.app
if [[ ! -d "$app" && -d "$HOME/Applications/Obsidian.app" ]]; then
  app="$HOME/Applications/Obsidian.app"
fi
if [[ ! -d "$app" ]]; then
  [[ $# -eq 0 ]] || fail "Obsidian Desktop is missing."
  command -v brew >/dev/null || fail "Install Homebrew first (https://brew.sh)."
  HOMEBREW_NO_ANALYTICS=1 HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1 brew install --cask obsidian
fi
/usr/bin/codesign --verify --deep --strict "$app"
/usr/sbin/spctl --assess --type execute "$app"
info="$app/Contents/Info.plist"
[[ $(/usr/bin/plutil -extract CFBundleIdentifier raw "$info") == md.obsidian ]] || fail "Unexpected application identifier."
echo "Obsidian $(/usr/bin/plutil -extract CFBundleShortVersionString raw "$info") · $app"

# Keep personal knowledge outside the checkout and leave app settings alone.
umask 077
vault="$HOME/Knowledge/Personal"
for dir in "$HOME/Knowledge" "$vault" "$vault/Boards" "$vault/Daily"; do
  [[ ! -L "$dir" ]] || fail "Refusing a symbolic link at $dir"
  if [[ ! -d "$dir" ]]; then
    [[ $# -eq 0 ]] || fail "Missing directory: $dir"
    mkdir "$dir"
  fi
done
example="$vault/Boards/example-task.canvas"
[[ ! -L "$example" ]] || fail "Refusing a symbolic link at $example"
if [[ $# -eq 0 && ! -e "$example" ]]; then
  cp -n "$here/../examples/example-task.canvas" "$example"
fi
[[ -f "$example" ]] || fail "Missing example board: $example"
echo "Local vault folder · $vault"
