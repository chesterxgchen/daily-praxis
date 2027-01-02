#!/bin/bash
# Obsidian Desktop includes Canvas, Graph view and Backlinks.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
source "$here/common.sh"
check=0
mode=auto
for arg in "$@"; do
  case "$arg" in
    --check) check=1 ;;
    --desktop|--headless)
      [[ $mode == auto ]] || fail "Select only one desktop mode."
      mode=$arg ;;
    *) fail "Usage: $0 [--check] [--headless|--desktop]" ;;
  esac
done
if [[ $mode == auto ]]; then
  mode=--desktop
  if [[ $os == linux && -z ${DISPLAY:-} && -z ${WAYLAND_DISPLAY:-} ]]; then
    mode=--headless
  fi
fi

if [[ $mode == --headless ]]; then
  echo "Headless mode · preparing the vault without Obsidian Desktop."
elif [[ $os == darwin ]]; then
  app=/Applications/Obsidian.app
  if [[ ! -d "$app" && -d "$HOME/Applications/Obsidian.app" ]]; then
    app="$HOME/Applications/Obsidian.app"
  fi
  if [[ ! -d "$app" ]]; then
    [[ $check == 0 ]] || fail "Obsidian Desktop is missing."
    command -v brew >/dev/null || fail "Install Homebrew first (https://brew.sh)."
    HOMEBREW_NO_ANALYTICS=1 HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1 brew install --cask obsidian
  fi
  /usr/bin/codesign --verify --deep --strict "$app"
  /usr/sbin/spctl --assess --type execute "$app"
  info="$app/Contents/Info.plist"
  [[ $(/usr/bin/plutil -extract CFBundleIdentifier raw "$info") == md.obsidian ]] || fail "Unexpected application identifier."
  echo "Obsidian $(/usr/bin/plutil -extract CFBundleShortVersionString raw "$info") · $app"
else
  version=1.16.2
  case "$arch" in
    arm64)
      image="Obsidian-$version-arm64.AppImage"
      sha=c51b0cc379c66987be663c8fd0e6bb6a7555cabe9051f290dc7a6b2e2cf5975d ;;
    amd64)
      image="Obsidian-$version.AppImage"
      sha=f864abc0c82497b1487ba764f1b5332beb1673cd37ceb76c948f4d71fc73b8b5 ;;
  esac
  target="$HOME/.local/bin/obsidian"
  verify_binary() {
    [[ -f "$1" && -x "$1" && ! -L "$1" ]] || fail "Expected an executable AppImage at $1"
    check_digest "$1" "$sha"
  }
  [[ ! -L "$target" && ! -L "$HOME/.local/bin" ]] || fail "Refusing an install destination symlink."
  if [[ -e "$target" ]]; then
    verify_binary "$target"
    echo "Obsidian $version · $target"
  elif command -v obsidian >/dev/null; then
    echo "Using existing Obsidian on PATH · $(command -v obsidian)"
  else
    [[ $check == 0 ]] || fail "Obsidian Desktop is missing."
    install_binary "https://github.com/obsidianmd/obsidian-releases/releases/download/v$version/$image" "$sha" "$target"
    echo "Obsidian $version · $target"
  fi
fi

# Keep personal knowledge outside the checkout and leave app settings alone.
umask 077
vault="$HOME/Knowledge/Personal"
for dir in "$HOME/Knowledge" "$vault" "$vault/Boards" "$vault/Daily"; do
  [[ ! -L "$dir" ]] || fail "Refusing a symbolic link at $dir"
  if [[ ! -d "$dir" ]]; then
    [[ $check == 0 ]] || fail "Missing directory: $dir"
    mkdir "$dir"
  fi
done
example="$vault/Boards/example-task.canvas"
[[ ! -L "$example" ]] || fail "Refusing a symbolic link at $example"
if [[ $check == 0 && ! -e "$example" ]]; then
  cp -n "$here/../examples/example-task.canvas" "$example"
fi
[[ -f "$example" ]] || fail "Missing example board: $example"
echo "Local vault folder · $vault"
