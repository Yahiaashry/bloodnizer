#!/usr/bin/env bash
# Install the Bloodnizer skill into one or more AI coding agents (macOS / Linux).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="$(cd "$SCRIPT_DIR/.." && pwd)/skills/bloodnizer"

if [ ! -f "$SKILL_SRC/SKILL.md" ]; then
  echo "error: could not find $SKILL_SRC/SKILL.md" >&2
  exit 1
fi

usage() {
  cat <<'EOF'
Usage: ./scripts/install.sh [TARGET...]

Targets:
  all           Install to every detected global agent directory (default)
  claude        ~/.claude/skills/bloodnizer
  cursor        ~/.cursor/skills/bloodnizer
  codex         ~/.agents/skills/bloodnizer
  antigravity   ~/.gemini/config/skills/bloodnizer
  opencode      ~/.config/opencode/skills/bloodnizer
  project       ./.agents/skills/bloodnizer (current working directory)
EOF
}

install_to() {
  local dest="$1"
  mkdir -p "$(dirname "$dest")"
  rm -rf "$dest"
  cp -R "$SKILL_SRC" "$dest"
  echo "Installed bloodnizer -> $dest"
}

if [ $# -eq 0 ]; then
  set -- all
fi

for target in "$@"; do
  case "$target" in
    -h|--help)
      usage
      exit 0
      ;;
    claude)
      install_to "$HOME/.claude/skills/bloodnizer"
      ;;
    cursor)
      install_to "$HOME/.cursor/skills/bloodnizer"
      ;;
    codex)
      install_to "$HOME/.agents/skills/bloodnizer"
      ;;
    antigravity)
      install_to "$HOME/.gemini/config/skills/bloodnizer"
      ;;
    opencode)
      install_to "$HOME/.config/opencode/skills/bloodnizer"
      ;;
    project)
      install_to "$(pwd)/.agents/skills/bloodnizer"
      ;;
    all)
      install_to "$HOME/.agents/skills/bloodnizer"
      [ -d "$HOME/.claude" ] && install_to "$HOME/.claude/skills/bloodnizer"
      [ -d "$HOME/.cursor" ] && install_to "$HOME/.cursor/skills/bloodnizer"
      [ -d "$HOME/.gemini" ] && install_to "$HOME/.gemini/config/skills/bloodnizer"
      [ -d "$HOME/.config/opencode" ] && install_to "$HOME/.config/opencode/skills/bloodnizer"
      ;;
    *)
      echo "error: unknown target '$target'" >&2
      usage
      exit 2
      ;;
  esac
done
