# llm-wiki Claude Code Hooks

Hooks keep your vault’s Memory Stack and optional **session memory** current during Claude sessions. Definitions live in **`hooks/hooks.json`** (Claude Code) and **`hooks/cursor-hooks.json`** (Cursor), loaded when the plugin is installed. The scripts need Bash; `llm_wiki_memory.sh` also needs **`jq`** and exits silently without it.

## Behavior comparison

| Hook | When it runs | `wake-up` | Vault `git snapshot` | Notes |
|------|----------------|-----------|------------------------|-------|
| **PreCompact** (`llm_wiki_precompact.sh`) | Before Claude compresses context | Yes | Yes — `pre-compact checkpoint` | Also runs `build-site --if-stale`. |
| **Stop** (`llm_wiki_stop.sh`) | On each Claude stop | Yes (if `wiki/` changed or first run) | **No** | Also `build-site --if-stale`. Skips when nothing changed since `~/.llm-wiki/last-stop`. |
| **Stop** (`llm_wiki_memory.sh`) | On each Claude stop | No | No | Session memory: writes **`llm-wiki/.current-session`**, optional **`memory log`** (see below). |
| **PostCompact** (`llm_wiki_memory.sh`) | After compaction | No | No | Session memory: saves **`compact_summary`** when **`memory.enabled`**. |
| **SessionEnd** (`llm_wiki_memory.sh`) | End of session | No | No | Session memory: final tag save; keep work fast (default ~1.5s timeout). |
| **SessionEnd** (`llm_wiki_session_cleanup.sh`) | End of session | No | No | Opt-in (`LLM_WIKI_CLEANUP_NPX=1`): SIGTERM stray `npx`/repo `node_modules` processes for this plugin path only. |

**Session memory** is **opt-in** via **`memory.enabled`** in **`llm-wiki/config.json`**. If disabled, `llm_wiki_memory.sh` still writes **`.current-session`**, and the `memory` commands it calls do nothing.

### `llm_wiki_memory.sh`

- Reads **stdin JSON** from Claude Code: **`session_id`**, **`hook_event_name`**, and event-specific fields.
- **Always** (when `session_id` is present): atomically writes **`llm-wiki/.current-session`** so **`llm-wiki memory … --current`** works without passing an id.
- **Stop:** appends a round entry via **`llm-wiki memory log --session-id … --message-preview …`** (truncated assistant preview). Skips when **`stop_hook_active`** is true to avoid loops.
- **PostCompact:** **`llm-wiki memory save`** with **`--compact-summary`** and tag **`compact`**.
- **SessionEnd:** **`llm-wiki memory save`** with tag **`session-end`**.

See **wiki-session-memory** skill and **`commands/memory.md`**.

## `llm_wiki_precompact.sh`

Fires before Claude compresses its context window. Runs `wake-up --update-claude`, `build-site --if-stale` and a git snapshot so the next session starts with fresh L1 context.

## `llm_wiki_stop.sh`

Fires on every Claude stop. Updates the Memory Stack only if `wiki/` changed since the last run (or on first run when there is no `last-stop` file) — avoids no-op work on quiet sessions. Does **not** create a git snapshot by design.

## Setup

### Plugin install (recommended)

When llm-wiki is installed as a Claude Code plugin (marketplace install or a CLI that supports session plugin loading), hooks are **auto-loaded** from `hooks/hooks.json`. The scripts use `${CLAUDE_PLUGIN_ROOT}/bin/llm-wiki` to find the CLI — no PATH configuration needed.

### Manual install (standalone / dev clone)

If running hooks outside the plugin system, add `bin/` to your `PATH` or symlink `bin/llm-wiki`. Then add to `~/.claude/settings.json` (mirror the events in `hooks/hooks.json`, including **PostCompact**, **SessionEnd**, and the second **Stop** hook for memory):

```json
{
  "hooks": {
    "PreCompact": [{
      "matcher": "",
      "hooks": [{"type": "command",
        "command": "/absolute/path/to/wiki-llm/hooks/llm_wiki_precompact.sh"}]
    }],
    "Stop": [{
      "matcher": "",
      "hooks": [
        {"type": "command", "command": "/absolute/path/to/wiki-llm/hooks/llm_wiki_stop.sh"},
        {"type": "command", "command": "/absolute/path/to/wiki-llm/hooks/llm_wiki_memory.sh"}
      ]
    }],
    "PostCompact": [{
      "matcher": "",
      "hooks": [{"type": "command",
        "command": "/absolute/path/to/wiki-llm/hooks/llm_wiki_memory.sh"}]
    }],
    "SessionEnd": [{
      "matcher": "",
      "hooks": [{"type": "command",
        "command": "/absolute/path/to/wiki-llm/hooks/llm_wiki_memory.sh"}]
    }]
  }
}
```

Replace `/absolute/path/to/wiki-llm` with the actual path where you cloned this repo. The scripts fall back to `command -v llm-wiki` on PATH when `CLAUDE_PLUGIN_ROOT` is not set.

## Vault discovery order

Implemented once in [`_common.sh`](_common.sh) as `llm_wiki_find_vault`, sourced by
`llm_wiki_precompact.sh`, `llm_wiki_stop.sh`, and `llm_wiki_memory.sh`. First match wins:

1. `$LLM_WIKI_VAULT` (if it is a directory)
2. the path in `~/.llm-wiki/default-vault`
3. walking up from `$PWD` for `<dir>/llm-wiki/config.json`
4. walking up from `$PWD` for `<dir>/config.json` containing `"wiki_root"` — a vault
   laid out as a bare directory

`tests/test_hooks.py` checks that the three hooks discover the same layouts.


## Optional: clean up stray npx/node processes

**`hooks/llm_wiki_session_cleanup.sh`** runs on **SessionEnd** and does nothing unless you opt in, by setting this under **`env`** in **`~/.claude/settings.json`**:

```json
"LLM_WIKI_CLEANUP_NPX": "1"
```

It then sends **SIGTERM** to processes whose command line matches `npx` plus this plugin's root path, or `node` plus `node_modules` under that path. It leaves other projects' processes alone.

If no vault is found, hooks exit 0 silently. If a vault is found but `llm-wiki` is not on `PATH`, see Setup above.
