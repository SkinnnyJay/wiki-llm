#!/usr/bin/env bash
# llm_wiki_stop.sh — lightweight save on Claude stop
# Only updates if wiki/ changed since last run. Exit 0 always.
set -euo pipefail

# Hooks must always exit 0; a missing shared file must not change that.
_LLM_WIKI_COMMON="${BASH_SOURCE[0]%/*}/_common.sh"
[ -f "$_LLM_WIKI_COMMON" ] || exit 0
# shellcheck source=_common.sh
. "$_LLM_WIKI_COMMON"

VAULT=$(llm_wiki_find_vault) || exit 0
[ -n "$VAULT" ] || exit 0
LLM_WIKI_BIN=$(llm_wiki_resolve_bin) || exit 0

LAST_STOP="$HOME/.llm-wiki/last-stop"
WIKI_DIR="$VAULT/wiki"

# Check if wiki/ has changed since last stop (skip if first run — no last-stop file)
if [ -d "$WIKI_DIR" ] && [ -f "$LAST_STOP" ]; then
    WIKI_MTIME=$(find "$WIKI_DIR" -newer "$LAST_STOP" -name "*.md" 2>/dev/null | head -1)
    if [ -z "$WIKI_MTIME" ]; then
        exit 0  # nothing changed
    fi
fi

"$LLM_WIKI_BIN" --vault "$VAULT" wake-up --update-claude || true
"$LLM_WIKI_BIN" --vault "$VAULT" build-site --if-stale || true

# Update last-stop atomically
mkdir -p "$HOME/.llm-wiki"
TMP=$(mktemp "$HOME/.llm-wiki/last-stop.XXXXXX")
date > "$TMP"
mv "$TMP" "$LAST_STOP"

exit 0
