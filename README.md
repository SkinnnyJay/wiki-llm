<p align="center">
  <img src="docs/assets/readme-banner.png" alt="llm-wiki" width="100%" />
</p>

# llm-wiki

Compile source documents into a cited, linked Markdown wiki that coding agents can search.

[Website](https://skinnnyjay.github.io/wiki-llm/) · [Quickstart](docs/QUICKSTART.md) · [MIT license](LICENSE)

## What it is

- A Claude Code plugin and Python CLI; the same checkout works from Cursor and Codex.
- `raw/` holds captured sources. `wiki/` holds the pages your agent writes from them.
- `search`, `lint`, `validate` and an MCP server read the vault on your machine.
- Optional modules: session memory, knowledge graph, static viewer, retrieval benchmarks, web desk ([`apps/web`](apps/web/README.md)).
- No built-in telemetry. Optional services (Firecrawl, Perplexity and others) use your own keys.

<a id="install-claude-code"></a>

## Setup

You need Git and Python 3.12 or newer. The core CLI has no other Python dependencies. Optional tools are listed in [docs/INSTALL.md](docs/INSTALL.md#prerequisites).

In Claude Code:

```text
/plugin marketplace add https://github.com/SkinnnyJay/wiki-llm
/plugin install llm-wiki@wiki-llm
/reload-plugins
/llm-wiki:setup
```

From a clone:

```bash
git clone https://github.com/SkinnnyJay/wiki-llm.git
cd wiki-llm
./bin/llm-wiki setup --root . --defaults
```

This creates a vault in `./llm-wiki/`. Other install paths are in [docs/INSTALL.md](docs/INSTALL.md). The pip package contains only the CLI and MCP server; the commands, skills and agents come from the plugin install or a clone.

## Commands

Run from the clone as `./bin/llm-wiki <command>`.

| Command | What it does |
|---------|--------------|
| `setup` | Create a vault from the templates |
| `ingest file\|url <source>` | Capture a source into `raw/` |
| `validate` | Check the vault layout |
| `lint` | Report orphan pages, broken links and schema problems |
| `search <query>` | Search the vault |
| `build-site --serve` | Build the static viewer and serve it locally |
| `mcp` | Start the MCP server (stdio) |
| `doctor` | Diagnose vault health |

All commands: [docs/CLI.md](docs/CLI.md). Slash commands: [docs/SLASH-COMMANDS.md](docs/SLASH-COMMANDS.md).

## Example

```bash
printf '# Auth notes\n\nThe API uses OAuth 2.0 with PKCE.\n' > notes.md
./bin/llm-wiki ingest file ./notes.md --out notes/auth-notes.md
./bin/llm-wiki search OAuth
```

`search` returns JSON that includes `raw/notes/auth-notes.md`. To turn the captured note into wiki pages, run `/llm-wiki:ingest` in Claude Code. A small sample vault is in [`examples/minimal-vault/`](examples/minimal-vault/).

## Testing

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
./bin/llm-wiki smoke-test
```

Opt-in tiers: `--network`, `--claude`, `--codex`, `--browser`, `--rerank-smoke`. See [docs/ENV.md](docs/ENV.md).

## Links

| Topic | Where |
|-------|-------|
| How it fits together | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [ETHOS.md](docs/ETHOS.md) |
| Day-to-day workflows | [WORKFLOWS.md](docs/WORKFLOWS.md) |
| Ingest adapters | [docs/ADAPTERS.md](docs/ADAPTERS.md) |
| Page frontmatter and task files | [docs/FILE-FORMATS.md](docs/FILE-FORMATS.md) |
| Configuration and environment | [docs/CONFIGURATION.md](docs/CONFIGURATION.md), [docs/ENV.md](docs/ENV.md) |
| MCP, search backends, knowledge graph | [skills/references/mcp-and-kg.md](skills/references/mcp-and-kg.md) |
| Benchmarks | [benchmarks/README.md](benchmarks/README.md) |
| Credits | [NOTICE](NOTICE) |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md), [Code of Conduct](CODE_OF_CONDUCT.md) |
| Security | [SECURITY.md](SECURITY.md), [threat model](docs/THREAT-MODEL.md) |
| Changes | [CHANGELOG.md](CHANGELOG.md) |

## License

MIT. See [LICENSE](LICENSE).
