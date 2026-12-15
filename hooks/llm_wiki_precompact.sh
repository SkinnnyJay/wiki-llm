#!/usr/bin/env bash
# Exit code must always be 0: a failing hook must not interrupt Claude.
set -euo pipefail

_LLM_WIKI_COMMON="${BASH_SOURCE[0]%/*}/_common.sh"
[ -f "$_LLM_WIKI_COMMON" ] || exit 0
# shellcheck source=_common.sh
. "$_LLM_WIKI_COMMON"

VAULT=$(llm_wiki_find_vault) || exit 0
[ -n "$VAULT" ] || exit 0
LLM_WIKI_BIN=$(llm_wiki_resolve_bin) || exit 0

"$LLM_WIKI_BIN" --vault "$VAULT" wake-up --update-claude || true
"$LLM_WIKI_BIN" --vault "$VAULT" build-site --if-stale || true
"$LLM_WIKI_BIN" --vault "$VAULT" git snapshot --phase wiki -m "pre-compact checkpoint" || true

exit 0
