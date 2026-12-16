#!/usr/bin/env bash
# Install the agent-peers skill for omp (and any harness that reads ~/.agents/skills).
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
here="${here//\\//}"   # forward slashes: sed would eat backslash escapes like \t
home="${HOME:-${USERPROFILE:-}}"
[ -n "$home" ] || { echo "cannot resolve home; set AGENTS_SKILL_DIR" >&2; exit 1; }
dest="${AGENTS_SKILL_DIR:-$home/.agents/skills/agent-peers}"
mkdir -p "$dest"
cp "$here/skill/SKILL.md" "$dest/SKILL.md"
bin_path="$here/bin/agent-peers"
escaped="$(printf '%s' "$bin_path" | sed 's/[&\\|]/\\&/g')"
sed "s|__AGENTS_BIN__|$escaped|g" "$dest/SKILL.md" > "$dest/SKILL.md.tmp" && mv "$dest/SKILL.md.tmp" "$dest/SKILL.md"
printf 'skill  %s\n' "$dest/SKILL.md"
printf 'cli    %s\n' "$bin_path"
printf 'hint   export PATH="%s/bin:$PATH"   # then just: agent-peers ls\n' "$here"
