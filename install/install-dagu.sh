#!/bin/bash
# Install the standalone Dagu CLI. Leave user workflows and services alone.
set -euo pipefail
fail() { echo "$*" >&2; exit 1; }
[[ $# -eq 0 || ( $# -eq 1 && $1 == --check ) ]] || fail "Usage: $0 [--check]"
[[ $(uname -s) == Darwin && $(uname -m) == arm64 && $EUID != 0 ]] ||
  fail "Run as the Mac user in an Apple Silicon shell."

version=2.32.2
archive_sha=647c326b5e627e9a459cb6ba076c19a1c17cf71b2c60803d4d47aa1476901eb8
binary_sha=944ba7afd2cc276cdda1bcd9905ee6d51c45ce8ee08383e2fc354df224325a69
url="https://github.com/dagucloud/dagu/releases/download/v$version/dagu_${version}_darwin_arm64.tar.gz"
bindir="$HOME/.local/bin"
target="$bindir/dagu"

check_digest() {
  local result
  result=$(/usr/bin/shasum -a 256 "$1")
  [[ ${result%% *} == "$2" ]] || fail "SHA-256 mismatch for $1. Expected Dagu $version."
}

verify_cli() (
  [[ -f "$1" && ! -L "$1" && -x "$1" ]] || fail "Expected an executable file at $1"
  check_digest "$1" "$binary_sha"
  /usr/bin/codesign --verify --strict "$1"
  # Do not load project or personal Dagu settings during verification.
  cd /
  [[ $(/usr/bin/env -i HOME=/var/empty PATH=/usr/bin:/bin "$1" version) == "$version" ]] ||
    fail "Unexpected Dagu version."
)

[[ ! -L "$bindir" && ! -L "$target" ]] || fail "Refusing a symlink at the install destination."
if [[ -e "$target" ]]; then
  verify_cli "$target"
else
  [[ $# -eq 0 ]] || fail "Dagu is missing. Run install/install-dagu.sh first."
  umask 077
  mkdir -p "$bindir"
  work=$(mktemp -d "$bindir/.dagu-install.XXXXXXXX")
  trap 'rm -rf -- "${work:?}"' EXIT
  /usr/bin/curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 \
    "$url" -o "$work/release.tar.gz"
  check_digest "$work/release.tar.gz" "$archive_sha"
  /usr/bin/tar -xzf "$work/release.tar.gz" -C "$work" dagu
  verify_cli "$work/dagu"
  # The staging directory is on the same volume. Never overwrite another install.
  [[ ! -e "$target" && ! -L "$target" ]] || fail "Destination appeared during installation."
  /bin/mv -n "$work/dagu" "$target"
  [[ ! -e "$work/dagu" ]] || fail "Could not install $target"
fi
echo "Dagu $version · $target"
if [[ $(command -v dagu || true) != "$target" ]]; then
  echo 'Use "$HOME/.local/bin/dagu" explicitly or put "$HOME/.local/bin" first on PATH.'
fi
echo "No service or workflow started by this installer."
