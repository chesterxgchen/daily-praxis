#!/bin/bash
# Exercise only disposable copies of the public skills and client directories.
set -euo pipefail
umask 077
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
work=$(mktemp -d "${TMPDIR:-/tmp}/praxis-skills.XXXXXXXX")
work=$(cd "$work" && pwd -P)
trap 'rm -rf -- "${work:?}"' EXIT
export HOME="$work/fake home"
unset CLAUDE_CONFIG_DIR
mkdir -p "$work/checkout/install" "$work/checkout/skills"
cp "$repo/install/install-skills.sh" "$work/checkout/install/"
for name in task-board no-bs-brief; do
  mkdir "$work/checkout/skills/$name"
  cp "$repo/skills/$name/SKILL.md" "$work/checkout/skills/$name/"
done
cp "$repo/skills/no-bs-brief/LICENSE" "$work/checkout/skills/no-bs-brief/"
script="$work/checkout/install/install-skills.sh"
codex="$HOME/.agents/skills"
claude="$HOME/.claude/skills"
vault="$HOME/My notes"
expect_failure() {
  if "$script" "$@" >"$work/output" 2>&1; then
    echo "Unexpected success for $*" >&2
    exit 1
  fi
}

cd "$work"
expect_failure --check
expect_failure --client unknown
expect_failure --workspace relative
expect_failure --workspace
expect_failure --unrecognized
mv checkout/skills/no-bs-brief/LICENSE saved-license
expect_failure
mv saved-license checkout/skills/no-bs-brief/LICENSE
[[ ! -e "$HOME" ]]
echo "PASS missing installation, invalid arguments and missing license left HOME untouched"

# Stray files and other skills in a checkout must stay out of both clients.
mkdir checkout/skills/unrelated
touch checkout/skills/unrelated/SKILL.md checkout/skills/task-board/local-note.md
"$script" --client codex --workspace "$vault"
[[ ! -e "$HOME/.claude" && ! -e "$vault" ]]
"$script" --client claude --workspace "$vault"
"$script" --check --workspace "$vault"
for root in "$codex" "$claude"; do
  cmp "$repo/skills/no-bs-brief/LICENSE" "$root/no-bs-brief/LICENSE"
  cmp "$repo/skills/no-bs-brief/SKILL.md" "$root/no-bs-brief/SKILL.md"
  cmp "$repo/skills/task-board/SKILL.md" "$root/task-board/SKILL.md"
  [[ $(cat "$root/task-board/workspace.txt") == "$vault" ]]
  [[ ! -e "$root/unrelated" && ! -e "$root/task-board/local-note.md" ]]
done
[[ ! -e "$HOME/.codex/AGENTS.md" && ! -e "$HOME/.claude/CLAUDE.md" ]]
echo "PASS client selection, exact files, attribution and custom workspace"

# A hard link makes an unintended replacement detectable even with equal content.
ln "$codex/task-board/SKILL.md" original
"$script"
[[ "$codex/task-board/SKILL.md" -ef original ]]
expect_failure --workspace "$HOME/Other"
[[ $(cat "$claude/task-board/workspace.txt") == "$vault" ]]
echo "My edits" > "$codex/no-bs-brief/SKILL.md"
expect_failure --check
expect_failure
[[ $(cat "$codex/no-bs-brief/SKILL.md") == "My edits" ]]
echo "PASS reruns preserve existing skills and settings"

export CLAUDE_CONFIG_DIR="$work/separate profile"
mkdir -p "$CLAUDE_CONFIG_DIR/skills" "$work/elsewhere"
ln -s "$work/elsewhere" "$CLAUDE_CONFIG_DIR/skills/task-board"
expect_failure --client claude
[[ ! -e "$work/elsewhere/SKILL.md" ]]
export HOME="$work/clean"
unset CLAUDE_CONFIG_DIR
"$script"
"$script" --check
[[ ! -e "$HOME/.agents/skills/task-board/workspace.txt" ]]
[[ ! -e "$HOME/.claude/skills/task-board/workspace.txt" ]]
[[ ! -e "$HOME/Knowledge" ]]
echo "PASS symlink protection and default installation"
