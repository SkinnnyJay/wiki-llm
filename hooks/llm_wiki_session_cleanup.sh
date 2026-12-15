#!/usr/bin/env bash
# Optional SessionEnd cleanup of stray npx/node processes tied to this plugin checkout.
# Off unless LLM_WIKI_CLEANUP_NPX=1.
set -euo pipefail

if [ "${LLM_WIKI_CLEANUP_NPX:-}" != "1" ]; then
  exit 0
fi

ROOT="${CURSOR_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-}}"
if [ -z "$ROOT" ] || [ ! -d "$ROOT" ]; then
  exit 0
fi

ROOT_NORM=$(cd "$ROOT" && pwd)

_pat_npx="npx.*${ROOT_NORM}"
_pat_node_mod="node.*${ROOT_NORM}/node_modules"

pkill -TERM -f "${_pat_npx}" 2>/dev/null || true
pkill -TERM -f "${_pat_node_mod}" 2>/dev/null || true

exit 0
