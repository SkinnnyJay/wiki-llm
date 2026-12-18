# Changelog

All notable changes to the llm-wiki plugin are documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions use [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- The web desk removes its temporary prompt directory when a stream ends or is abandoned, and kills the `acpx` child when the client disconnects.
- The web desk starts Claude sessions with an async `spawn` that times out after two minutes and is killed on client abort, so a slow `npx` install no longer blocks every request.

### Security
- `/api/chat` rejects bodies over 256 KiB and prompts over 64K characters with 413, and allows two chat turns in flight (429 beyond).
- The web desk no longer trusts `X-Forwarded-Host` and rejects non-loopback `Origin` headers, closing a DNS-rebinding bypass of the loopback check.

### Removed
- More unused web desk code: the prompt-input action menu, attachment actions, select, tabs, command, hover-card and provider modules, the matching `ui` wrappers, message and conversation helpers nothing used, `invalidateSystemPromptCache`, and the `cmdk` dependency.
- Unused web desk components (reasoning, shimmer, message-branch, accordion, avatar, card, collapsible) and the `motion`, `@radix-ui/react-avatar` and `@radix-ui/react-use-controllable-state` dependencies.
- Unused config defaults `benchmark.chunking`, `benchmark.search.hybrid_fusion`, `query_expansion`, `triple_fts_rrf` and `performance.chromadb.embedding_model`. Existing vaults that still set them load without error.

### Changed
- `docs/INSTALL.md` has a "Use with Codex" section with the `codex mcp add` command.
- The minimum Python version is now 3.12, the oldest version CI tests.
- `ETHOS.md` and `WORKFLOWS.md` moved into `docs/`.
- GitHub Actions are pinned to commit SHAs; workflows declare permissions, concurrency and timeouts; `tests.yml` is now `ci.yml`.
- Issue templates are YAML forms; added CODEOWNERS, Dependabot configuration, `.editorconfig` and `.gitattributes`.
- Docs describe llm-wiki as a knowledge compiler (sources in, cited wiki out); session memory and web UI are optional, and the quickstart ends at **search**.
- `apps/web` requires Node 22.13 or newer; Next.js upgraded and vulnerable dependencies patched.
- New guides for ingest adapters and file formats, and a full `config.json` reference.

### Security
- **HTTP MCP without a token** — a loopback server rejects requests whose `Host` or `Origin` is not loopback (403), closing DNS rebinding from web pages.
- **`teardown --purge`** — refuses a directory without `config.json`, the home directory and the filesystem root; reports a failed delete.
- **`atomic_write_json`** — unique temp file per write, keeps the target's file mode (API keys in `settings.json` stay 0600) and writes through symlinks.
- **MCP local ingest gate** — block all local-path adapters (`file`, `pdf`, `pdf-*`, `convo`) when `allow_local_file_ingest` is false (hyphenated IDs + convo).
- **`wiki_configure`** — empty allowlist also denies `hooks.*` (blocks sound-command RCE via MCP).
- **`wiki_read_page`** — restricted to `wiki/`, `raw/`, `outputs/` (no `config.json` / token reads).
- **`safe_fetch`** — fail closed when peer IP cannot be verified (override: `LLM_WIKI_SAFE_FETCH_ALLOW_MISSING_PEER`).
- **`apps/web`** — reject non-loopback `Host` / `X-Forwarded-Host` on API routes.
- **DNS rebinding** — `safe_fetch` and `safe_request` connect only to an address their own lookup checked, keeping the hostname for Host, SNI and certificate checks. Playwright ingest answers every page request from that fetcher and points Chromium at a refusing proxy, so WebSockets, preconnects and WebRTC UDP cannot reach the network.
- **Outbound fetch policy** — the fetch `timeout` now bounds the whole response, so a server sending one byte at a time cannot hold a request open. Shared address space (100.64.0.0/10, also IPv4-mapped), the 6to4 relay range and site-local IPv6 are blocked, matching every non-public range. A redirect to an invalid port is refused instead of failing the ingest. Playwright ingest no longer lets a page read cross-origin replies that do not grant CORS.

### Added
- **Safer vault template defaults** — MCP ingest/benchmark tools off; optional integrations off; `ingestion_security.block_on_suspected` true.
- **Agent CI L0** — retrieval smoke + baseline R@5; L2 skill-evals skip without secret.
- **CLI** — `--json` emit helpers; ASCII OK/FAIL; Windows launcher improvements.
- **Knowledge compiler CLI** — `lint`, `diff`, `compile`, `knowledge-test`; `validate --schema`; `kg conflicts`; wiki page provenance schema (`sources`, `confidence`, `stale_after`, …).
- **MCP** — `wiki_search` defaults to `scope=wiki` (compiled knowledge first).
- **Compiler** — entity `knowledge_graph.aliases` on add/query/rebuild; light `allowed_predicates` ontology; claim IR → `outputs/claims.json`; surgical `compile --raw <path>`.
- **MCP knowledge CI** — `wiki_lint`, `wiki_compile`, `wiki_knowledge_test`; pytest job **Compile smoke** on a temp vault.
- **Compiler harden** — empty `--raw` scope no longer full-vaults; harden `normalize_raw_rel`; `mcp.compile_enabled` gate; doctor lint/claims/KG checks; `compile --stubs` → `outputs/stubs/` only; atomic lint/claims writes.

### Fixed
- The JSON knowledge graph takes a file lock around each update, so the CLI, hooks and MCP server no longer overwrite each other's triples. It creates `.kg.json.lock` beside the graph.
- `setup` reports clearly when templates are absent from a wheel install.
- `ingest youtube` works with `youtube-transcript-api` 1.x.
- `apps/web` no longer streams model reasoning as answer text.
- Skill commands no longer write to `raw/raw/`.
- `build-site --stop-serving` keeps the viewer record when the process identity cannot be checked.
- KG conflict CI ignores multi-valued structural predicates (`mentions`, `links_to`, …).
- `teardown --purge --yes --dry-run` no longer deletes the vault; it prints what it would remove.
- `benchmarks/iterate_lme_rerank.py --dry-run` no longer creates the output directory.
- `git log`, `git lifecycle` and `git query` handle a vault repository with no commits instead of raising a traceback.
- `graph --out` help names the real default, `<vault>/.tmp/llm-wiki-graph`.

- MCP `wiki_configure` no longer changes protected keys through a parent (`memory`) or child (`memory.dir.x`) key.
- Playwright ingest checks each request and redirect before it is sent, not only the final URL.
- Ingest refuses a `raw/` symlink that leaves the vault before writing anything.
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
