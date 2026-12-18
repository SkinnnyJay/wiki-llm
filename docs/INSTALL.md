# Install

For the first run after installing, follow the [quickstart](./QUICKSTART.md).

## Prerequisites

Required: Git and Python 3.12 or newer. The core CLI needs no Python packages.

Optional tools, needed only for the feature named:

| Tool | Needed for |
|------|------------|
| `jq` | The session memory hook. Without it the hook exits silently |
| `rg` (ripgrep) | Faster `grep` search backend |
| `pip install chromadb` | `chromadb` and `hybrid` search backends |
| `pip install pyyaml` | YAML task files for `research-loop` |
| Node 22.13 or newer | [`apps/web`](../apps/web/README.md) |
| Adapter packages (poppler, Playwright, bird, firecrawl and others) | Individual [ingest adapters](./ADAPTERS.md) |

Use a virtual environment for Python packages if your system Python refuses `pip install` (PEP 668). `requirements-optional.txt` lists the common ones.

## What ships where

| Install path | You get | `setup`, skills, hooks |
|--------------|---------|------------------------|
| Claude Code marketplace or Git clone | Full plugin (`skills/`, `commands/`, `templates/`, `bin/llm-wiki`) | Yes |
| Cursor or Codex on a clone | The same files, read through `AGENTS.md` and `rules/` | Yes |
| `pip install .` (wheel) | Python CLI and MCP modules only | No |

## Claude Code

```text
/plugin marketplace add https://github.com/SkinnnyJay/wiki-llm
/plugin install llm-wiki@wiki-llm
/reload-plugins
/llm-wiki:setup
```

The marketplace catalog is [`.claude-plugin/marketplace.json`](../.claude-plugin/marketplace.json).

## From a clone

```bash
git clone https://github.com/SkinnnyJay/wiki-llm.git
cd wiki-llm
./setup                                  # checks the CLI and prints next steps
./bin/llm-wiki setup --root . --defaults # creates ./llm-wiki/
./bin/llm-wiki --vault ./llm-wiki doctor
```

For a one-off Claude Code session against the clone, run `claude --plugin-dir /path/to/wiki-llm`.

Claude Code skips the plugin's skills and commands if the plugin folder contains a `.claude/` directory ([claude-code#44120](https://github.com/anthropics/claude-code/issues/44120)). A local marketplace install copies the whole folder, including virtual environments; `scripts/plugin_dev_slim.sh` lists what to remove first, and `--apply` removes it.

## MCP server

A plugin install in Claude Code or Cursor registers the stdio server from the plugin manifest. To register it by hand:

```bash
./bin/llm-wiki mcp install                          # .cursor/mcp.json in the plugin root
./bin/llm-wiki mcp install --project . --force      # .cursor/mcp.json in another project
```

Both forms also write `~/.claude/claude_desktop_config.json` when `~/.claude/` exists. Add `--vault PATH` before `mcp` to pin a vault. For any other MCP client, run `python3 /path/to/wiki-llm/scripts/mcp_server.py --vault /path/to/llm-wiki` as a stdio server.

### Use with Codex

Register the stdio server with the Codex CLI. Everything after `--` is the launch command:

```bash
codex mcp add llm-wiki -- python3 /path/to/wiki-llm/scripts/mcp_server.py --vault /path/to/llm-wiki
codex mcp list
```

This writes an `[mcp_servers.llm-wiki]` table to `~/.codex/config.toml` (or `$CODEX_HOME/config.toml`). Remove it with `codex mcp remove llm-wiki`. Codex needs no API key for this server.

By default, ingest, compile, lint and benchmark tools are off over MCP, and local-file ingest is refused. Other write tools (`wiki_configure`, `wiki_kg_add`, `memory_save` and so on) are on. Set `mcp.tools_mode` to `read_only` to turn all writes off. See [CONFIGURATION.md](./CONFIGURATION.md#mcp) and the [MCP reference](../skills/references/mcp-and-kg.md).

## Update

- Marketplace install: run `/plugin marketplace update wiki-llm`, then `/reload-plugins`.
- Clone: `git pull --ff-only`, then `./setup`.

After an update, `llm-wiki doctor --fix` adds new config keys to your vault. It also sets the config `version` to the current one and replaces `null` or empty values with the defaults, except for keys that hold secrets. A `null` `memory.max_sessions` becomes `50`, which prunes older sessions; set it to `0` first to keep them all.

## Uninstall

```bash
llm-wiki build-site --stop-serving     # stop a background viewer, if you started one
llm-wiki teardown                      # remove the built viewer (wiki/.og/)
llm-wiki teardown --artifacts --yes    # remove search, graph, hash, tag and metrics indexes
llm-wiki teardown --purge --yes        # delete the whole vault, including raw/ and wiki/
```

Add `--dry-run` to any of the `teardown` commands to see what would be removed without changing anything. `--artifacts` and `--purge` still need `--yes`. `--purge` also refuses any directory that lacks a `config.json` with a `wiki_root` key next to both `wiki/` and `raw/`, and any vault that contains your home or current directory.

Then:

- In Claude Code, run `/plugin uninstall llm-wiki@wiki-llm`.
- Remove the `llm-wiki` entry from any MCP config that `mcp install` wrote.
- Remove hook entries you added by hand to `~/.claude/settings.json`, and any keys that `integrations set-key` or the wizard stored there.
- Stop any `llm-wiki mcp start` background process. Its log is `.mcp-sse.log` in the vault.
- `~/.llm-wiki/` holds hook state and can be deleted.

## Windows

`bin\llm-wiki.cmd` runs the CLI, and CI smoke-tests `pip install .`, `setup` and `doctor` on Windows. The hooks and the `scripts/serve-*.sh` helpers are Bash scripts, and the `pdf-marker` and `pdf-mineru` adapters look for a Unix-style virtual environment (`bin/python`). Use WSL for those.

## Wheel (CLI and MCP modules only)

```bash
pip install .
llm-wiki --version
```

The wheel has no `templates/`, `skills/` or `commands/`, so `llm-wiki setup` exits with an error. The package is not published on PyPI.
