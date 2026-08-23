#!/usr/bin/env bash
# Shared preamble for llm-wiki hooks. Sourced, never executed directly.
#
# `_llm_wiki_find_vault` and the CLI-resolution block were copy-pasted into three
# hooks and had already drifted: llm_wiki_stop.sh was missing the `config.json`
# + `"wiki_root"` branch its two siblings have, so for a vault laid out as a bare
# directory the Stop hook found nothing and exited 0 -- `wake-up --update-claude`
# and `build-site --if-stale` silently never ran, while the identical resolution
# on PreCompact succeeded. The failure mode was silence.

# Discovery order (keep hooks/README.md in step with this list):
#   1. $LLM_WIKI_VAULT
#   2. ~/.llm-wiki/default-vault
#   3. walking $PWD upwards for <dir>/llm-wiki/config.json
#   4. walking $PWD upwards for <dir>/config.json containing "wiki_root"
llm_wiki_find_vault() {
    if [ -n "${LLM_WIKI_VAULT:-}" ] && [ -d "$LLM_WIKI_VAULT" ]; then
        echo "$LLM_WIKI_VAULT"; return 0
    fi
    local default="$HOME/.llm-wiki/default-vault"
    if [ -f "$default" ]; then
        local v; v=$(tr -d '[:space:]' < "$default")
        if [ -d "$v" ]; then echo "$v"; return 0; fi
    fi
    local dir="$PWD"
    while [ "$dir" != "/" ]; do
        if [ -f "$dir/llm-wiki/config.json" ]; then echo "$dir/llm-wiki"; return 0; fi
        if [ -f "$dir/config.json" ] && grep -q '"wiki_root"' "$dir/config.json" 2>/dev/null; then
            echo "$dir"; return 0
        fi
        dir=$(dirname "$dir")
    done
    return 1
}

# Resolve the CLI: plugin root first, then PATH. `quiet` suppresses the
# not-found notice (llm_wiki_memory.sh has always been silent here).
llm_wiki_resolve_bin() {
    local quiet="${1:-}"
    local root="${CURSOR_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-}}"
    local bin="${root}/bin/llm-wiki"
    if [ -n "$root" ] && [ -x "$bin" ]; then
        echo "$bin"; return 0
    fi
    if command -v llm-wiki >/dev/null 2>&1; then
        echo "llm-wiki"; return 0
    fi
    if [ -z "$quiet" ]; then
        echo "llm-wiki: not found via plugin or PATH; hook skipped" >&2
    fi
    return 1
}
