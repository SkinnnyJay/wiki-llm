# llm-wiki — quickstart

**Goal:** Compile one source into an agent-ready wiki page, then **query** it.  
**Labeling:** Ingest → Compile → Query (directories stay **`raw/`** / **`wiki/`**).

---

**Terminology**

| Term | Meaning |
|------|---------|
| **Vault** | Your knowledge folder (usually `./llm-wiki/`): `wiki/`, `raw/`, `config.json`. |
| **Plugin repo** | This **wiki-llm** repository: CLI, skills, commands, templates. |
| **Compile** | Merge **`raw/`** evidence into curated **`wiki/`** (skills / pipeline), then run quality gates. |

**Primary install:** Claude Code marketplace (see **[`INSTALL.md`](./INSTALL.md)**).  
**Also:** open this clone in Cursor/Codex (`AGENTS.md`); optional wheel = CLI/MCP modules only (no scaffold).

---

## Five-minute path (basic)

Install first: [INSTALL.md](./INSTALL.md).

### Claude Code (recommended)

```text
/plugin marketplace add https://github.com/SkinnnyJay/wiki-llm
/plugin install llm-wiki@wiki-llm
/reload-plugins
/llm-wiki:setup
```

Then ingest a source into **`raw/`**, compile with **`/llm-wiki:ingest`** (writes **`wiki/`**), and ask with **`/llm-wiki:query`**.

### CLI

From a clone of the plugin repo:

```bash
./bin/llm-wiki setup --root . --defaults
./bin/llm-wiki --vault ./llm-wiki ingest file ./README.md --out notes/readme-clip.md
./bin/llm-wiki --vault ./llm-wiki validate
./bin/llm-wiki --vault ./llm-wiki search "llm-wiki"
```

The CLI only fills `raw/`; an agent writes the `wiki/` pages (`/llm-wiki:ingest`). Optional next steps: `./bin/llm-wiki --vault ./llm-wiki lint` and `./bin/llm-wiki mcp`. All commands: [`CLI.md`](./CLI.md).

**Next:** [`WORKFLOWS.md`](../WORKFLOWS.md) and [`ETHOS.md`](../ETHOS.md).

---

## Capability tiers

| Tier | You want… | Start here |
|------|-------------|------------|
| **Basic** | Ingest → compile → **search** | This page |
| **Intermediate** | Lint/schema gates, git, static viewer | [`WORKFLOWS.md`](../WORKFLOWS.md), **wiki-lint**, `viewer` in config |
| **Advanced** | MCP, hybrid search, KG contradictions | [`skills/references/mcp-and-kg.md`](../skills/references/mcp-and-kg.md) |
| **Optional** | Session memory, benchmarks, research loops, web desk | [`wiki-session-memory`](../skills/wiki-session-memory/SKILL.md), [`benchmarks/`](../benchmarks/README.md), [`FILE-FORMATS.md`](./FILE-FORMATS.md#research-tasks), [`apps/web`](../apps/web/README.md) |
| **Maintainer** | Plugin tests, agent-doc sync | [`CONTRIBUTING.md`](../CONTRIBUTING.md) |

---

## Feature → doc map

| Feature | Doc |
|---------|-----|
| Compile one source end-to-end | This page |
| Claude Code install | [`INSTALL.md`](./INSTALL.md) |
| Ingest adapters | [`ADAPTERS.md`](./ADAPTERS.md) |
| Configuration | [`CONFIGURATION.md`](./CONFIGURATION.md) |
| Slash commands | [`SLASH-COMMANDS.md`](./SLASH-COMMANDS.md) |
| Skills | [`skills/*/SKILL.md`](../skills/) |
| Evidence layers | [`ETHOS.md`](../ETHOS.md) |
| Architecture | [`ARCHITECTURE.md`](./ARCHITECTURE.md) |
| MCP + search | [`skills/references/mcp-and-kg.md`](../skills/references/mcp-and-kg.md) |
| Optional session memory | [`skills/wiki-session-memory/SKILL.md`](../skills/wiki-session-memory/SKILL.md) |

---

## Example vault

Minimal sample: **[`examples/minimal-vault/`](../examples/minimal-vault/)**.
