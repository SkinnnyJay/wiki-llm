# Minimal example vault

This directory is a **small working vault** (same layout as `llm-wiki setup` produces): `wiki/`, `raw/`, `config.json`, `CLAUDE.md`.

## Use it

- **Copy** into your repo as **`llm-wiki/`** (rename this folder), then run:

  ```sh
  llm-wiki --vault llm-wiki validate --wikilinks
  llm-wiki --vault llm-wiki build-site
  ```

- Or **scaffold fresh** with `llm-wiki setup --root . --defaults` and use this folder only as a reference.

`config.json` keeps **`git.enabled`: false** and **`benchmark.enabled`: false** to stay small. Network integrations and the MCP ingest, compile, benchmark and local-file tools are off. Other MCP write tools are on (`mcp.tools_mode` is `full`); set it to `read_only` to turn them off.

See **[`docs/QUICKSTART.md`](../../docs/QUICKSTART.md)** in the plugin repo.
