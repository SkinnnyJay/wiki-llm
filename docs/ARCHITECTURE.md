# llm-wiki architecture (overview)

## Two products in one repo

| | **Vault (compiled knowledge)** | **Plugin (compiler + delivery)** |
|---|-----------|-----------------|
| **What** | Your knowledge folder (`llm-wiki/`): immutable `raw/`, curated `wiki/`, `config.json` | This repository: CLI, compile/lint gates, skills, MCP, templates |
| **Where** | Your project (or `--vault` / `LLM_WIKI_VAULT`) | Cloned / marketplace plugin path |

Optional modules (session memory, benchmarks, `apps/web`) share the same plugin but are **not** the core compiler product.

## What ships where

| Surface | Plugin clone / marketplace | pip wheel |
|---------|------------------------------|-----------|
| CLI + MCP modules | Yes | Yes |
| `templates/`, skills, commands | Yes | No (`setup` refuses) |
| Agent desk `apps/web` | Yes (optional) | No |

## Data flow (compiler)

```mermaid
flowchart TB
  subgraph vault [Vault]
    raw[raw/ evidence]
    wiki[wiki/ compiled]
    mem[raw/memory/ optional]
  end
  src[sources: files, URLs, APIs]
  CLI[bin/llm-wiki ingest]
  COMP[compile / wiki-ingest]
  GATES[validate lint schema]
  SEARCH[search + MCP]
  src --> CLI
  CLI --> raw
  raw --> COMP
  COMP --> wiki
  wiki --> GATES
  GATES --> SEARCH
  mem --> SEARCH
```

- **Ingest** writes evidence to **`raw/`**; **wiki-ingest** (in chat/skills) curates **`wiki/`**.
- **`raw validate`** skips **`raw/memory/`**; session files are still **searchable** (e.g. `scope=memory`).
- **Benchmarks** (`llm-wiki benchmark …`) exercise retrieval against the vault index; metrics go to **`storage.metrics_db`** (see [`benchmarks/README.md`](../benchmarks/README.md)).

## Agent instructions

- **`docs/AGENTS.shared.md`** is the single source for **`AGENTS.md`**, **`CLAUDE.md`**, and Cursor rules — run **`bin/llm-wiki sync-agent-docs`** after edits.

## Further reading

- [`docs/QUICKSTART.md`](./QUICKSTART.md) — tiers and first commands.
- [`docs/ADAPTERS.md`](./ADAPTERS.md), [`docs/FILE-FORMATS.md`](./FILE-FORMATS.md) — adapters and file formats.
- [`skills/references/mcp-and-kg.md`](../skills/references/mcp-and-kg.md) — MCP, search, KG, session memory tools.
- [`docs/THREAT-MODEL.md`](./THREAT-MODEL.md) — trust boundaries and hardening.
- [`ETHOS.md`](../ETHOS.md) — evidence layers.
