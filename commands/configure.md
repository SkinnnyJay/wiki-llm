---
description: Change vault settings after setup through MCP wiki_configure, the CLI configure -i, or the wiki-setup sections.
---

# Configure — vault settings (without full re-setup)

**`/llm-wiki:configure`** is the **quick path** to change **`llm-wiki/config.json`** after the vault exists. For a **full wizard** or **memory-only** (`memory.*`), use **`/llm-wiki:setup`** (wiki-setup) instead. To **verify** the vault after changes, use **`/llm-wiki:status`** (**`commands/status.md`** / **wiki-status**).

## When to use what

| Situation | What to do |
|-----------|------------|
| One or a few keys (e.g. `mcp.search_backend`, `knowledge_graph.enabled`) | This command: **MCP `wiki_configure`** when connected, else **`llm-wiki configure -i`** or a small **preview → confirm → write** edit |
| Several toggles in one pass (viewer, git, MCP, KG, search backend) | **`llm-wiki configure -i`** in a terminal (interactive wizard) |
| Session memory only (`memory.enabled`, `memory.dir`, …) | **`/llm-wiki:setup`** → **memory-only** track |
| Full vault reconfigure | **`/llm-wiki:setup`** → **full** or **vault-only** |

## MCP `wiki_configure` (when MCP is connected)

- **Inputs:** `key` — dot-separated path (e.g. `mcp.search_backend`); `value` — string (parsed as JSON when valid).
- **Examples:** `viewer.enabled` → `"false"` (JSON boolean); `persona.name` → `"Ada"`.
- **Allowlist:** If **`mcp.configure_allowlist`** is a **non-empty** list, only matching keys are allowed. An **empty** allowlist (the default) refuses `mcp.*`, `security.*`, `ingestion_security.*`, `storage.*`, `hooks.*`, `memory.dir`, `benchmark.data_cache_dir` and `benchmark.results_dir`. Change those with **`llm-wiki configure -i`** or by editing the file. All keys: **`docs/CONFIGURATION.md`**.

## CLI (terminal)

```bash
# Interactive — persona, OG URL, feature toggles, MCP, search backend, KG
llm-wiki configure -i

# Non-interactive (see flags)
llm-wiki configure --help
```

Vault resolution: **`LLM_WIKI_VAULT`**, **`--vault`**, or default **`./llm-wiki`** (same as other `llm-wiki` commands).

## Agent workflow (Claude)

1. **Resolve vault** — confirm path (`LLM_WIKI_VAULT`, `./llm-wiki`, or user-provided).
2. **Ask what to change** — map user intent to dot path(s); read current **`config.json`** if helpful.
3. **Prefer MCP** — if **`wiki_configure`** is available and the key is permitted (see above), call it after the user confirms the new value.
4. **No MCP** — run **`llm-wiki configure -i`** (user terminal) **or** show a **preview diff** of `config.json` and write only after explicit confirmation (same **iron rule** as wiki-setup for destructive overwrites).
5. **Follow-ups** — after search/MCP/backend changes, mention **`llm-wiki validate`** and reindex / **`kg rebuild`** when relevant (see **`skills/references/mcp-and-kg.md`**).

## Arguments

$ARGUMENTS

## Smoke check

- **CLI:** From a project with a vault, run **`llm-wiki configure -i`**, save, and confirm **`config.json`** updated.
- **Prompt:** With MCP enabled, change one permitted key (for example `viewer.enabled`) via **`wiki_configure`** and verify the file on disk.
