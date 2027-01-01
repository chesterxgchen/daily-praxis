#!/bin/bash
# Optional, offline installation of the two public Daily Praxis skills.
set -euo pipefail
umask 077

usage() {
  echo "Usage: $0 [--client codex|claude|both] [--workspace /absolute/vault/path] [--check]"
}
fail() { echo "$*" >&2; exit 1; }

client=both
workspace=
check=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --client) [[ $# -ge 2 ]] || fail "Missing client"; client=$2; shift 2 ;;
    --workspace)
      [[ $# -ge 2 && $2 == /* && $2 != *$'\n'* && $2 != *$'\r'* ]] ||
        fail "Use a single absolute path for --workspace."
      workspace=$2
      shift 2 ;;
    --check) check=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

[[ ${HOME:-} == /* && $HOME != / ]] || fail "Set HOME to your user directory."
case "$client" in
  codex) roots=("$HOME/.agents") ;;
  claude) roots=("${CLAUDE_CONFIG_DIR:-$HOME/.claude}") ;;
  both) roots=("$HOME/.agents" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}") ;;
  *) fail "Choose codex, claude or both." ;;
esac

src=$(cd "$(dirname "$0")/.." && pwd -P)/skills
[[ ! -L "$src" ]] || fail "Unexpected source link at $src"
# Copy only the listed files, even if the checkout has extra local material.
skills=(task-board no-bs-brief)
for name in "${skills[@]}"; do
  [[ ! -L "$src/$name" ]] || fail "Unexpected source link at $src/$name"
done
for file in task-board/SKILL.md no-bs-brief/SKILL.md no-bs-brief/LICENSE; do
  [[ -f "$src/$file" && ! -L "$src/$file" ]] || fail "Missing or unsafe source $file"
done

matches() {
  local target=$1 file
  shift
  for file in "$@"; do
    [[ -f "$target/${file##*/}" && ! -L "$target/${file##*/}" ]] || return 1
    cmp -s "$file" "$target/${file##*/}" || return 1
  done
  if [[ "$target" == */task-board && -n "$workspace" ]]; then
    [[ -f "$target/workspace.txt" && ! -L "$target/workspace.txt" ]] || return 1
    printf '%s\n' "$workspace" | cmp -s - "$target/workspace.txt" || return 1
  fi
}

result=0
for root in "${roots[@]}"; do
  [[ "$root" == /* && "$root" != / && ! -L "$root" && ! -L "$root/skills" ]] ||
    fail "Expected a local, absolute client directory at $root"
  for name in "${skills[@]}"; do
    target="$root/skills/$name"
    files=("$src/$name/SKILL.md")
    if [[ "$name" == no-bs-brief ]]; then files+=("$src/$name/LICENSE"); fi

    if [[ -L "$target" || ( -e "$target" && ! -d "$target" ) ]]; then
      fail "Refusing to replace $target"
    elif [[ -d "$target" ]]; then
      if matches "$target" "${files[@]}"; then
        echo "Current · $target"
      else
        echo "Kept existing directory · $target differs from the requested installation" >&2
        result=1
      fi
    elif [[ $check == 1 ]]; then
      echo "Missing · $target" >&2
      result=1
    else
      mkdir -p "$root/skills"
      # Claim a new directory exclusively. Publish the entry point last.
      mkdir "$target"
      if [[ "$name" == task-board && -n "$workspace" ]]; then
        printf '%s\n' "$workspace" > "$target/workspace.txt"
      elif [[ "$name" == no-bs-brief ]]; then
        cp "$src/$name/LICENSE" "$target/"
      fi
      cp "$src/$name/SKILL.md" "$target/"
      matches "$target" "${files[@]}" || fail "Verification failed for $target"
      echo "Installed · $target"
    fi
  done
done
exit "$result"
