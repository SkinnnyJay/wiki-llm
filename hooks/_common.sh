#!/usr/bin/env bash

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
