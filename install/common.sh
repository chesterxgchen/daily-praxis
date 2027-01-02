#!/bin/bash
# Shared by the binary installers. Compatible with the Bash 3.2 shipped by macOS.
fail() { echo "$*" >&2; exit 1; }
[[ $EUID != 0 && ${HOME:-} == /* && $HOME != / ]] || fail "Run as a regular user with an absolute HOME."

case "$(uname -s)" in
  Darwin) os=darwin ;;
  Linux) os=linux ;;
  *) fail "Supported operating systems are macOS and Linux." ;;
esac
case "$(uname -m)" in
  arm64|aarch64) arch=arm64 ;;
  x86_64|amd64) arch=amd64 ;;
  *) fail "Supported architectures are ARM64 and x86-64." ;;
esac
# Read by the component installers that source this file.
# shellcheck disable=SC2034
readonly os arch

check_digest() {
  local actual
  if command -v sha256sum >/dev/null; then
    actual=$(sha256sum "$1")
  else
    actual=$(shasum -a 256 "$1")
  fi
  [[ ${actual%% *} == "$2" ]] || fail "SHA-256 mismatch: $1"
}

download() {
  curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 "$1" -o "$2"
  check_digest "$2" "$3"
}

# Use a private staging directory on the destination volume. Never overwrite a binary.
install_binary() (
  local url=$1 archive_sha=$2 target=$3 work
  umask 077
  [[ ! -L "${target%/*}" && ! -e "$target" && ! -L "$target" ]] || fail "Unsafe destination: $target"
  mkdir -p "${target%/*}"
  work=$(mktemp -d "${target%/*}/.praxis.XXXXXXXX")
  trap 'rm -rf -- "${work:?}"' EXIT
  download "$url" "$work/executable" "$archive_sha"
  chmod 700 "$work/executable"
  verify_binary "$work/executable"
  # Both paths are on the same volume. A concurrent install cannot be replaced.
  [[ ! -e "$target" && ! -L "$target" ]] || fail "Destination appeared: $target"
  ln "$work/executable" "$target"
)
