#!/usr/bin/env bash
# Install the change-report skill for one or more AI coding agents.
#
#   ./install.sh                 # install for every agent found on this machine
#   ./install.sh claude codex    # only these agents
#   ./install.sh --project ~/code/my-app   # also add per-project rules (Cursor rule + AGENTS.md)
#   ./install.sh --uninstall
#
# Agents: claude, codex, cursor, gemini, copilot
# A shared copy always goes to ~/.agent-skills/change-report; the per-project
# rule files point there.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="change-report"
CANON="$HOME/.agent-skills/$NAME"

declare -A DEST=(
  [claude]="$HOME/.claude/skills/$NAME"
  [codex]="${CODEX_HOME:-$HOME/.codex}/skills/$NAME"
  [cursor]="$HOME/.cursor/skills/$NAME"
  [gemini]="$HOME/.gemini/skills/$NAME"
  [copilot]="$HOME/.copilot/skills/$NAME"
)
declare -A HOMEDIR=(
  [claude]="$HOME/.claude" [codex]="${CODEX_HOME:-$HOME/.codex}" [cursor]="$HOME/.cursor"
  [gemini]="$HOME/.gemini" [copilot]="$HOME/.copilot"
)

agents=() ; project="" ; uninstall=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) project="$(cd "$2" && pwd)"; shift 2 ;;
    --uninstall) uninstall=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    claude|codex|cursor|gemini|copilot) agents+=("$1"); shift ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

if [[ ${#agents[@]} -eq 0 ]]; then
  for a in claude codex cursor gemini copilot; do
    [[ -d "${HOMEDIR[$a]}" ]] && agents+=("$a")
  done
fi

copy_skill() {  # $1 = destination
  local dst="$1"
  [[ "$(cd "$(dirname "$dst")" 2>/dev/null && pwd)/$(basename "$dst")" == "$SRC" ]] && return 0
  rm -rf "$dst"; mkdir -p "$dst"
  (cd "$SRC" && tar --exclude='./evals' --exclude='*-workspace' --exclude='__pycache__' \
      --exclude='./.change-report' -cf - .) | (cd "$dst" && tar -xf -)
  chmod +x "$dst/scripts/change_report.py" "$dst/install.sh" 2>/dev/null || true
}

strip_block() {  # remove an existing change-report block from a file
  local f="$1"
  [[ -f "$f" ]] || return 0
  python3 - "$f" <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
s2 = re.sub(r"\n?<!-- change-report:start -->.*?<!-- change-report:end -->\n?", "\n", s, flags=re.S)
open(p, "w").write(s2.strip("\n") + "\n" if s2.strip() else "")
PY
}

if [[ $uninstall -eq 1 ]]; then
  for a in claude codex cursor gemini copilot; do
    [[ -d "${DEST[$a]}" ]] && rm -rf "${DEST[$a]}" && echo "removed ${DEST[$a]}"
  done
  rm -rf "$CANON" && echo "removed $CANON"
  if [[ -n "$project" ]]; then
    rm -f "$project/.cursor/rules/$NAME.mdc"
    strip_block "$project/AGENTS.md"
    echo "removed project rules from $project"
  fi
  exit 0
fi

command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }
command -v git >/dev/null || { echo "git is required" >&2; exit 1; }

copy_skill "$CANON"
echo "✓ shared copy      $CANON"
for a in "${agents[@]}"; do
  copy_skill "${DEST[$a]}"
  printf '✓ %-16s %s\n' "$a" "${DEST[$a]}"
done

if [[ -n "$project" ]]; then
  mkdir -p "$project/.cursor/rules"
  sed "s#__SKILL_DIR__#$CANON#g" "$SRC/adapters/cursor-rule.mdc" > "$project/.cursor/rules/$NAME.mdc"
  echo "✓ cursor rule      $project/.cursor/rules/$NAME.mdc"
  strip_block "$project/AGENTS.md"
  { [[ -s "$project/AGENTS.md" ]] && echo; sed "s#__SKILL_DIR__#$CANON#g" "$SRC/adapters/AGENTS.md.snippet"; } >> "$project/AGENTS.md"
  echo "✓ AGENTS.md        $project/AGENTS.md  (read by Codex, Gemini CLI, Copilot, Windsurf, Aider and others)"
fi

cat <<EOF

Done. Try it after your agent finishes a change:
  "show me what you changed and how to verify it"
Or ask for it up front:
  "fix the login bug and give me a change report"
EOF
