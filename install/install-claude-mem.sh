#!/bin/bash
# Install the reviewed bundle without registering a plugin or starting a worker.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
source "$here/common.sh"
[[ $# -eq 0 || ( $# -eq 1 && $1 == --check ) ]] || fail "Usage: $0 [--check]"
revision=790093ff8449a213253d6579cb4063cf0d5ddfbf
source_sha=20ecd41bb955f1c7793ae0f1e01fe2c0bb630834fcc90a405af4116e19946941
bun_version=1.5.0
case "$arch" in
  arm64) bun_arch=aarch64 ;;
  amd64) bun_arch=x64 ;;
esac
case "${os}_$arch" in
  darwin_arm64)
    bun_sha=e3d35bfaf0357970b42e86afecd4d7fce02a9be7e3b3434de5de71fec75f2f9e
    bun_exe=1a41a4c12c8d5ea97ae760da50fdd914a8c912214ac12581026530f75f3a3a00 ;;
  darwin_amd64)
    bun_sha=0e6cc1a5b78e5b49bf6a05ff357fe5e68558db6c69880271d33959039bc7c30d
    bun_exe=c446966a6e02f8c630c70668432c847c5a2e1638d0495bcd29ba48db4debba5d ;;
  linux_arm64)
    bun_sha=ede5afe3192cab3d7cfcb808735136e214ee831e062695aeabec5c056aed9a28
    bun_exe=7f88e16aa5cf5a683d25b6896d10f1c9bd3d3c060055f668c309904da4d04a29
    node_arch=arm64
    node_sha=925aa6157dd37542d0d7f2e28b7bf61e7b39284411210b0498bc3788db4aef68
    node_exe=9507fea66ea788dfb2bbef1380ef6ef8940697ef1de15bee62b279e6cfef035c ;;
  linux_amd64)
    bun_sha=ad27ca7de655a39872dbc6827bb41cd1bdc321eeeacb6d84861d28908784f7b6
    bun_exe=323303f7f3d43ff465f76d452a6a3a4a95c1493f76a4441b3f819f9a4e197f63
    node_arch=x64
    node_sha=bd6b6c31e377bad9ad579bed72e5bc11f4c879ac9452ad51d30e646ea3d828df
    node_exe=ad19784f7e90ba789a099eccba77ede8dc90a778c424f1c10a70fed3ff903fdc ;;
esac
bun_package="bun-$os-$bun_arch"
root="$HOME/.local/share/agent-workspace"
target="$root/claude-mem-$revision"

if [[ $os == darwin ]] && ! command -v node >/dev/null; then
  [[ $# -eq 0 ]] || fail "Node.js is missing."
  command -v brew >/dev/null || fail "Install Homebrew first (https://brew.sh)."
  HOMEBREW_NO_ANALYTICS=1 HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1 brew install node
fi
compatible_node() {
  node -e 'require("node:sqlite"); if (!process.features.typescript || !require("node:module").stripTypeScriptTypes) process.exit(1)'
}
[[ -f "$here/../tests/synthetic/check-source.mjs" && -f "$here/../tests/synthetic/pinned.mjs" ]] || fail "Run these scripts from a checkout that includes tests/synthetic/."
export DO_NOT_TRACK=1
umask 077

verify_bundle() (
  cd "$1"
  if [[ $os == linux && -f bin/node ]]; then
    check_digest bin/node "$node_exe"
    export PATH="$PWD/bin:$PATH"
  fi
  compatible_node || fail "Use Node.js with SQLite and TypeScript support (tested with 26.7.0)."
  check_digest bin/bun "$bun_exe"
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
  if [[ $os == linux ]] && ! compatible_node >/dev/null 2>&1; then
    # Keep the fallback runtime private to this bundle. Never replace the system Node.
    node_pkg="node-v26.7.0-linux-$node_arch"
    download "https://nodejs.org/dist/v26.7.0/$node_pkg.tar.gz" "$work/node.tgz" "$node_sha"
    tar -xzOf "$work/node.tgz" "$node_pkg/bin/node" > "$work/bundle/bin/node"
    chmod 700 "$work/bundle/bin/node"
    check_digest "$work/bundle/bin/node" "$node_exe"
    "$work/bundle/bin/node" --version >/dev/null ||
      fail "Cannot run Node.js. Check glibc and libatomic (libatomic1 on Debian or Ubuntu)."
  fi
  download "https://codeload.github.com/thedotmack/claude-mem/tar.gz/$revision" "$work/source.tgz" "$source_sha"
  download "https://registry.npmjs.org/@oven/$bun_package/-/$bun_package-$bun_version.tgz" "$work/bun.tgz" "$bun_sha"
  tar -xzf "$work/source.tgz" --strip-components 1 -C "$work/bundle/source"
  tar -xzf "$work/bun.tgz" -C "$work/bundle/bin" --strip-components 2 package/bin/bun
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
