# llm-wiki — quickstart

Compile one source into a wiki page, then query it. The steps are ingest, compile and query; the directories are `raw/` and `wiki/`.

## Terms

| Term | Meaning |
|------|---------|
| Vault | Your knowledge folder (usually `./llm-wiki/`): `wiki/`, `raw/`, `config.json`. |
| Plugin repo | This wiki-llm repository: CLI, skills, commands, templates. |
| Compile | Merge `raw/` evidence into curated `wiki/` (skills / pipeline), then run quality gates. |

The primary install is the Claude Code marketplace ([INSTALL.md](./INSTALL.md)). You can also open a clone in Cursor or Codex (`AGENTS.md`). The wheel has only the CLI and MCP modules and cannot scaffold a vault.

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

Then ingest a source into `raw/`, compile with `/llm-wiki:ingest` (writes `wiki/`), and ask with `/llm-wiki:query`.

### CLI

From a clone of the plugin repo:

```bash
./bin/llm-wiki setup --root . --defaults
./bin/llm-wiki --vault ./llm-wiki ingest file ./README.md --out notes/readme-clip.md
./bin/llm-wiki --vault ./llm-wiki validate
./bin/llm-wiki --vault ./llm-wiki search "llm-wiki"
```

The CLI only fills `raw/`; an agent writes the `wiki/` pages (`/llm-wiki:ingest`). Optional next steps: `./bin/llm-wiki --vault ./llm-wiki lint` and `./bin/llm-wiki mcp`. All commands: [`CLI.md`](./CLI.md).

Next: [`WORKFLOWS.md`](WORKFLOWS.md) and [`ETHOS.md`](ETHOS.md).

---

## Capability tiers

| Tier | You want… | Start here |
|------|-------------|------------|
| Basic | Ingest → compile → search | This page |
| Intermediate | Lint/schema gates, git, static viewer | [`WORKFLOWS.md`](WORKFLOWS.md), wiki-lint, `viewer` in config |
| Advanced | MCP, hybrid search, KG contradictions | [`skills/references/mcp-and-kg.md`](../skills/references/mcp-and-kg.md) |
| Optional | Session memory, benchmarks, research loops, web desk | [`wiki-session-memory`](../skills/wiki-session-memory/SKILL.md), [`benchmarks/`](../benchmarks/README.md), [`FILE-FORMATS.md`](./FILE-FORMATS.md#research-tasks), [`apps/web`](../apps/web/README.md) |
| Maintainer | Plugin tests, agent-doc sync | [`CONTRIBUTING.md`](../CONTRIBUTING.md) |

---

## Example vault

Minimal sample: [`examples/minimal-vault/`](../examples/minimal-vault/).
