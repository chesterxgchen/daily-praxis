#!/bin/bash
# Install the reviewed bundle without registering a plugin or starting a worker.
set -euo pipefail
fail() { echo "$*" >&2; exit 1; }
[[ $(uname -s) == Darwin && $(uname -m) == arm64 && $EUID != 0 ]] || fail "Run as the Mac user in an Apple Silicon shell."
[[ $# -eq 0 || ( $# -eq 1 && $1 == --check ) ]] || fail "Usage: $0 [--check]"
here=$(cd "$(dirname "$0")" && pwd)
revision=790093ff8449a213253d6579cb4063cf0d5ddfbf
source_sha=20ecd41bb955f1c7793ae0f1e01fe2c0bb630834fcc90a405af4116e19946941
bun_version=1.5.0
bun_sha=e3d35bfaf0357970b42e86afecd4d7fce02a9be7e3b3434de5de71fec75f2f9e
root="$HOME/.local/share/agent-workspace"
target="$root/claude-mem-$revision"

if ! command -v node >/dev/null; then
  [[ $# -eq 0 ]] || fail "Node.js is missing."
  command -v brew >/dev/null || fail "Install Homebrew first (https://brew.sh)."
  HOMEBREW_NO_ANALYTICS=1 HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1 brew install node
fi
node -e 'require("node:sqlite"); if (!process.features.typescript || !require("node:module").stripTypeScriptTypes) process.exit(1)' ||
  fail "Use Node.js with built-in SQLite and TypeScript support (tested with 26.7.0)."
[[ -f "$here/../tests/synthetic/check-source.mjs" && -f "$here/../tests/synthetic/pinned.mjs" ]] || fail "Run these scripts from a checkout that includes tests/synthetic/."
export DO_NOT_TRACK=1
umask 077

check_digest() {
  local actual
  actual=$(/usr/bin/shasum -a 256 "$1")
  [[ ${actual%% *} == "$2" ]] || fail "SHA-256 mismatch: $1"
}

fetch_archive() {
  /usr/bin/curl -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 "$1" -o "$2"
  check_digest "$2" "$3"
}

verify_bundle() (
  cd "$1"
  check_digest bin/bun 1a41a4c12c8d5ea97ae760da50fdd914a8c912214ac12581026530f75f3a3a00
  check_digest source/plugin/bun.lock 00e96005d9f7f7956bc76788bffe40d39a8304c7116ce0db53f235d585802889
  check_digest source/plugin/scripts/worker-service.cjs 449ab3fa95af761022af1bf686773191bdb1b7e18819554e5783aab99893ddb7
  [[ $(bin/bun --version) == "$bun_version" ]] || fail "Unexpected Bun version."
  cd source/plugin
  node <<'JS'
const manifest = require('./package.json')
if (manifest.name !== 'claude-mem-plugin' || manifest.version !== '18.4.0') throw Error('Unexpected plugin')
for (const name of Object.keys(manifest.dependencies)) {
  if (!require('node:fs').existsSync('node_modules/' + name + '/package.json')) throw Error('Missing ' + name)
}
for (const name of ['zod/v3', 'zod/v4', 'zod/v4-mini']) require.resolve(name)
console.log('Claude-Mem', manifest.version, '· Node.js', process.version, '· sharp', require('sharp').versions.sharp)
JS
  ../../bin/bun --no-env-file --no-install -e 'import { z } from "zod"; console.log("Bun", Bun.version, z.string().parse("OK"))'
  cd ..
  node "$here/../tests/synthetic/check-source.mjs"
)

[[ ! -L "$root" && ! -L "$target" ]] || fail "Refusing a symbolic link at the install destination."
if [[ -e "$target" ]]; then
  verify_bundle "$target"
else
  [[ $# -eq 0 ]] || fail "Missing install: $target"
  mkdir -p "$root"
  work=$(mktemp -d "$root/.install.XXXXXXXX")
  trap 'rm -rf -- "${work:?}"' EXIT
  mkdir -p "$work/bundle/bin" "$work/bundle/source"
  fetch_archive "https://codeload.github.com/thedotmack/claude-mem/tar.gz/$revision" "$work/source.tgz" "$source_sha"
  fetch_archive "https://registry.npmjs.org/@oven/bun-darwin-aarch64/-/bun-darwin-aarch64-$bun_version.tgz" "$work/bun.tgz" "$bun_sha"
  /usr/bin/tar -xzf "$work/source.tgz" --strip-components 1 -C "$work/bundle/source"
  /usr/bin/tar -xzf "$work/bun.tgz" -C "$work/bundle/bin" --strip-components 2 package/bin/bun
  (
    cd "$work/bundle/source/plugin"
    export BUN_INSTALL_CACHE_DIR="$work/bun-cache"
    ../../bin/bun --no-env-file install --frozen-lockfile --ignore-scripts --filter claude-mem-plugin
  )
  verify_bundle "$work/bundle"
  [[ ! -e "$target" && ! -L "$target" ]] || fail "Destination appeared during installation."
  mv -n "$work/bundle" "$target"
  [[ ! -e "$work/bundle" ]] || fail "Could not publish bundle."
fi
echo "Private bundle · $target"
echo "No hooks registered or workers started by this installer."
