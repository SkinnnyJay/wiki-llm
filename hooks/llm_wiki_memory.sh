#!/usr/bin/env bash
# llm_wiki_memory.sh — session memory (Stop, PostCompact, SessionEnd). Exit 0 always.
set -euo pipefail

# Hooks must always exit 0; a missing shared file must not change that.
_LLM_WIKI_COMMON="${BASH_SOURCE[0]%/*}/_common.sh"
[ -f "$_LLM_WIKI_COMMON" ] || exit 0
# shellcheck source=_common.sh
. "$_LLM_WIKI_COMMON"

# Read the hook payload before anything can consume stdin.
INPUT=$(cat || true)

VAULT=$(llm_wiki_find_vault) || exit 0
[ -n "$VAULT" ] || exit 0
LLM_WIKI_BIN=$(llm_wiki_resolve_bin "quiet") || exit 0

if ! command -v jq >/dev/null 2>&1; then
  exit 0
fi

SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // empty')
HOOK_EVENT=$(echo "$INPUT" | jq -r '.hook_event_name // empty')
if [ -z "$SESSION_ID" ]; then exit 0; fi

TMP=$(mktemp "$VAULT/.current-session.XXXXXX")
echo "$SESSION_ID" > "$TMP"
mv "$TMP" "$VAULT/.current-session"

if [ "$HOOK_EVENT" = "Stop" ]; then
  STOP_ACTIVE=$(echo "$INPUT" | jq -r '.stop_hook_active // false')
  if [ "$STOP_ACTIVE" = "true" ]; then exit 0; fi
  # Write preview to a temp file — do not pass via argv (quotes/newlines/box-drawing break shell quoting).
  PREV=$(mktemp "${TMPDIR:-/tmp}/llm_wiki_mem_preview.XXXXXX")
  trap 'rm -f "$PREV"' EXIT
  echo "$INPUT" | jq -r '.last_assistant_message // ""' > "$PREV"
  "$LLM_WIKI_BIN" --vault "$VAULT" memory log \
    --session-id "$SESSION_ID" \
    --message-preview-file "$PREV" || true
  exit 0
fi

if [ "$HOOK_EVENT" = "PostCompact" ]; then
  COMPACT_SUMMARY=$(echo "$INPUT" | jq -r '.compact_summary // empty')
  "$LLM_WIKI_BIN" --vault "$VAULT" memory save \
    --session-id "$SESSION_ID" \
    --compact-summary "$COMPACT_SUMMARY" \
    --tags "compact" || true
  exit 0
fi

if [ "$HOOK_EVENT" = "SessionEnd" ]; then
  "$LLM_WIKI_BIN" --vault "$VAULT" memory save \
    --session-id "$SESSION_ID" \
    --tags "session-end" || true
  exit 0
fi

exit 0
