# Changelog

All notable changes to the llm-wiki plugin are documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions use [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.0] - 2026-12-24

### Added
- `node scripts/release.mjs` bumps the version files, rolls this changelog and opens the release pull request; `--publish` tags and creates the GitHub release.
- Vault template defaults are safer: MCP ingest and benchmark tools, and optional integrations, are off, and `ingestion_security.block_on_suspected` is true.
- CI runs a retrieval smoke test against a stored baseline R@5. Skill evals skip when the secret is absent.
- Knowledge compiler commands: `lint`, `diff`, `compile` and `knowledge-test`, plus `validate --schema` and `kg conflicts`. Wiki pages can carry provenance fields (`sources`, `confidence`, `stale_after`).
- Compiler: entity `knowledge_graph.aliases` on add, query and rebuild, an `allowed_predicates` ontology, a claim list written to `outputs/claims.json`, and `compile --raw <path>` to compile one source.
- MCP tools `wiki_lint`, `wiki_compile` and `wiki_knowledge_test`, and a CI job that compiles a temporary vault.
- `--json` output helpers, ASCII OK/FAIL markers and a better Windows launcher.
- `docs/INSTALL.md` has a "Use with Codex" section with the `codex mcp add` command.
- Guides for ingest adapters and file formats, and a full `config.json` reference.

### Changed
- MCP `wiki_search` defaults to `scope=wiki`, so compiled knowledge comes first.
- `compile --stubs` writes only to `outputs/stubs/`, and lint and claims files are written atomically. `doctor` checks lint, claims and the knowledge graph.
- The `mcp.compile_enabled` setting gates the compile tool.
- The minimum Python version is 3.12, the oldest version CI tests.
- `ETHOS.md` and `WORKFLOWS.md` moved into `docs/`.
- GitHub Actions are pinned to commit SHAs. Workflows declare permissions, concurrency and timeouts, and `tests.yml` is now `ci.yml`.
- Issue templates are YAML forms. Added CODEOWNERS, Dependabot configuration, `.editorconfig` and `.gitattributes`.
- Docs describe llm-wiki as a knowledge compiler (sources in, cited wiki out). Session memory and the web UI are optional, and the quickstart ends at search.
- `apps/web` requires Node 22.13 or newer. Next.js is upgraded and vulnerable dependencies are patched.

### Fixed
- The web desk removes its temporary prompt directory when a stream ends or is abandoned, and kills the `acpx` child when the client disconnects.
- The web desk starts Claude sessions with an async `spawn` that times out after two minutes and is killed on client abort, so a slow `npx` install no longer blocks every request.
- `apps/web` no longer streams model reasoning as answer text.
- An empty `--raw` scope no longer compiles the whole vault, and `normalize_raw_rel` rejects more malformed paths.
- The JSON knowledge graph takes a file lock around each update, so the CLI, hooks and MCP server no longer overwrite each other's triples. The lock file is `.kg.json.lock` beside the graph.
- `setup` reports clearly when templates are absent from a wheel install.
- `ingest youtube` works with `youtube-transcript-api` 1.x.
- Skill commands no longer write to `raw/raw/`.
- `build-site --stop-serving` keeps the viewer record when the process identity cannot be checked.
- KG conflict CI ignores multi-valued structural predicates (`mentions`, `links_to`, and similar).
- `teardown --purge --yes --dry-run` no longer deletes the vault. It prints what it would remove.
- `benchmarks/iterate_lme_rerank.py --dry-run` no longer creates the output directory.
- `git log`, `git lifecycle` and `git query` handle a vault repository with no commits instead of raising a traceback.
- `graph --out` help names the real default, `<vault>/.tmp/llm-wiki-graph`.
- MCP `wiki_configure` no longer changes protected keys through a parent (`memory`) or child (`memory.dir.x`) key.
- Playwright ingest checks each request and redirect before it is sent, not only the final URL.
- Ingest refuses a `raw/` symlink that leaves the vault before writing anything.

### Security
- `/api/chat` rejects bodies over 256 KiB and prompts over 64K characters with 413, and allows two chat turns in flight (429 beyond).
- The web desk no longer trusts `X-Forwarded-Host` and rejects non-loopback `Host` and `Origin` headers on API routes, closing a DNS-rebinding bypass of the loopback check.
- HTTP MCP without a token rejects requests whose `Host` or `Origin` is not loopback (403), closing DNS rebinding from web pages.
- `teardown --purge` refuses a directory without `config.json`, the home directory and the filesystem root, and reports a failed delete.
- `atomic_write_json` uses a unique temp file per write, keeps the target's file mode (API keys in `settings.json` stay 0600) and writes through symlinks.
- The MCP local ingest gate blocks every local-path adapter (`file`, `pdf`, `pdf-*`, `convo`) when `allow_local_file_ingest` is false, including hyphenated adapter IDs.
- `wiki_configure` with an empty allowlist also denies `hooks.*`, which blocked sound-command code execution through MCP.
- `wiki_read_page` reads only `wiki/`, `raw/` and `outputs/`, so `config.json` and tokens cannot be read.
- `safe_fetch` fails closed when the peer IP cannot be verified. `LLM_WIKI_SAFE_FETCH_ALLOW_MISSING_PEER` overrides this.
- `safe_fetch` and `safe_request` connect only to an address their own lookup checked, keeping the hostname for Host, SNI and certificate checks. Playwright ingest answers every page request from that fetcher and points Chromium at a refusing proxy, so WebSockets, preconnects and WebRTC UDP cannot reach the network.
- The fetch `timeout` now bounds the whole response, so a server sending one byte at a time cannot hold a request open. Shared address space (100.64.0.0/10, also IPv4-mapped), the 6to4 relay range and site-local IPv6 are blocked, matching every non-public range. A redirect to an invalid port is refused instead of failing the ingest. Playwright ingest no longer lets a page read cross-origin replies that do not grant CORS.

### Removed
- Unused web desk code: the prompt-input action menu, attachment actions, select, tabs, command, hover-card and provider modules, the matching `ui` wrappers, message and conversation helpers nothing used, `invalidateSystemPromptCache`, and the `cmdk` dependency.
- Unused web desk components (reasoning, shimmer, message-branch, accordion, avatar, card, collapsible) and the `motion`, `@radix-ui/react-avatar` and `@radix-ui/react-use-controllable-state` dependencies.
- Unused config defaults `benchmark.chunking`, `benchmark.search.hybrid_fusion`, `query_expansion`, `triple_fts_rrf` and `performance.chromadb.embedding_model`. Existing vaults that still set them load without error.

## [0.3.0] — 2026-07-28

First public release. It adds application security, `doctor` and onboarding, installable packaging, MCP protocol negotiation and the optional `apps/web`, on top of the CLI, ingest adapters, skills, agents, hooks, vault template, static viewer and D3 graph from earlier unreleased versions.

### Security
- **Vault paths** — reject path-escape attempts so file operations remain within the configured vault.
- **URL ingest** — `safe_fetch` validates destination addresses and redirect hops to mitigate SSRF.
- **MCP** — harden HTTP exposure with loopback and token controls; restrict configuration and write-capable tools; stdio binds `LLM_WIKI_VAULT` like SSE.
- **Indexes** — quarantine corrupt knowledge-graph and raw indexes rather than treating them as empty and overwriting them.
- **Ingest size caps** — bound download/body size for user-URL adapters.
- **Threat model + disclosure** — `docs/THREAT-MODEL.md`, `SECURITY.md`, `NOTICE`, light CoC / issue / PR templates.

### Added
- **`llm-wiki doctor [--fix]`** — vault health diagnostics with safe repairs; MCP `wiki_doctor`; slim **wiki-status** over doctor.
- **`/llm-wiki:onboard`** + **wiki-onboard** — first-run router to setup / configure / doctor.
- **CLI** — **`search`**, Windows **`bin/llm-wiki.cmd`**, **`teardown --artifacts`**, version SSOT via **`--version`**.
- **CLI** — **`build-site`** / **`build-og`**: **`--serve`**, **`--serve-background`**, **`--stop-serving`**, **`--port`**.
- **`apps/web`** — optional agent desk (tracked; typecheck CI); not part of the default plugin runtime.
- **Packaging** — installable wheel via `pyproject.toml`; CI empty-venv / wheel smoke (`pypi-smoke`).
- **Skill-evals workflow** — scheduled/manual credential-gated evals (`.github/workflows/skill-evals.yml`).
- **Session memory** — opt-in **`memory.*`**, **`llm-wiki memory …`**, MCP memory tools, hooks, **wiki-session-memory**.
- **`playwright` ingest adapter** — headless Chromium fetch to **`raw/`** with setup/wizard hints.

### Changed
- **MCP protocol** — advertise `2025-11-25`; retain `2024-11-05` for clients that explicitly negotiate that legacy revision. No future protocol date is advertised.
- **MCP layout** — split helpers under `scripts/mcp/` with lazy init (no import-time exit).
- **Skills** — lean setup/status bodies + references; `when_to_use`; SKILL-TEMPLATE invocation matrix; vault-path preamble.
- **Viewer** — mobile/a11y basics; vendor CDN + SRI where applicable.
- **Deps** — chromadb / pytest floors; ruff pre-commit bump; absolute `PYTHONPATH` in CI.
- **Docs** — README, install, CLI and configuration cleanup.

### Fixed
- **CLI** — bare `llm-wiki` (no subcommand) prints help and exits **0**.
- **CLI** — **`setup`** accepts **`--vault`** after the subcommand.
- **Session memory (hooks)** — Stop hook passes multiline assistant text via **`--message-preview-file`**.
- **Ingest** — **`hackernews`** single-item fetch, pacing, clearer HTTP errors.
- **Plugin MCP** — args use **`${CLAUDE_PLUGIN_ROOT}/scripts/mcp_server.py`**.
- **Claude Code plugin skills** — do not sync **`.claude/`** into the plugin root ([anthropics/claude-code#44120](https://github.com/anthropics/claude-code/issues/44120)).

[Unreleased]: https://github.com/SkinnnyJay/wiki-llm/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/SkinnnyJay/wiki-llm/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/SkinnnyJay/wiki-llm/releases/tag/v0.3.0
