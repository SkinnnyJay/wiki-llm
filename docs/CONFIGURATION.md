# Configuration

Settings live in `config.json` at the vault root (usually `llm-wiki/config.json`). A missing key takes the default below, which comes from [`scripts/lib/config_defaults.py`](../scripts/lib/config_defaults.py). The [vault template](../templates/llm-wiki/config.json) that `setup` copies overrides some of them; those are marked "template".

<a id="configuration-full"></a>

## Changing settings

- In Claude Code: `/llm-wiki:configure`.
- In a terminal: `llm-wiki configure -i`, or `llm-wiki configure --help` for single flags.
- By hand: edit the file. `llm-wiki doctor` checks it, and `doctor --fix` adds missing keys, updates `version` and fills `null` or empty non-secret values with defaults.

Over MCP, `wiki_configure` cannot change `mcp.*`, `security.*`, `ingestion_security.*`, `storage.*`, `hooks.*`, `memory.dir`, `benchmark.data_cache_dir` or `benchmark.results_dir` unless `mcp.configure_allowlist` lists them.

## `persona`, `wiki_root`

| Key | Default | Meaning |
|-----|---------|---------|
| `persona.name` | `"Gennie"` | Display name agents use |
| `wiki_root` | `"llm-wiki"` | Vault folder name. Hooks use this key to recognise a vault laid out as a bare directory |

## `viewer`

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `true` | Allow `build-site` |
| `port` | `8765` | Port for `build-site --serve` |
| `open_file_scheme` | `"file"` | "Open file" links: `file`, `cursor` or `vscode` |
| `og_base_url` | `""` | Accepted but unused: the viewer emits no Open Graph tags |
| `folder_labels` | `{}` | Display names for wiki folders |

## `graph`

| Key | Default | Meaning |
|-----|---------|---------|
| `port` | `8890` | Port `graph` prints and `scripts/serve-graph.sh` uses |
| `tag_edges`, `include_raw_nodes`, `curated_by_edges` | `true` | Which edges and nodes the graph includes |

## `integrations`

One object per [ingest adapter](./ADAPTERS.md), keyed by adapter id. `enabled` turns it on or off; an adapter with no entry is enabled. `api_key_env` names the environment variable holding its key. The template ships `firecrawl`, `perplexity`, `twitter`, `brave` and `playwright` disabled.

## `ingestion_security`, `ingestion_dedup`, `ingestion_tagging`, `ingestion`

| Key | Default | Meaning |
|-----|---------|---------|
| `ingestion_security.enabled` | `true` | Scan new files for prompt-injection patterns |
| `ingestion_security.block_on_suspected` | `true` | Exit 2 on a suspected file unless `--force` |
| `ingestion_security.log_to_raw_frontmatter` | `true` | Write the result into the file; `false` writes a sidecar file |
| `ingestion_security.llm_triage` | `false` | Print a reminder to review suspected files. No model is called |
| `ingestion_dedup.enabled` | `true` | Hash content and report duplicates |
| `ingestion_dedup.block_on_duplicate` | `false` | Delete a duplicate and exit 2 |
| `ingestion_tagging.enabled` | `true` | Add `llm_wiki_tags` |
| `ingestion_tagging.auto_detect` | `true` | Detect tags from the content |
| `ingestion_tagging.llm_detect` | `false` | Not implemented; turning it on only prints a warning |
| `ingestion.max_download_bytes` | `33554432` | Largest response `ingest url` accepts (32 MiB) |

## `pdf`

| Key | Default | Meaning |
|-----|---------|---------|
| `default_adapter` | `"pdf"` | Engine behind `ingest pdf` |
| `max_cost_usd` | `1.0` | If the estimated Vision cost is higher, `ingest pdf` uses `pdf-marker` |

## `git`

Vault Git is separate from your project's repository.

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `false` (template `true`) | Allow `llm-wiki git …` |
| `init_on_setup` | `false` (template `true`) | `setup` creates the repository |
| `snapshot_after_ingest`, `snapshot_after_build` | `false` | Commit automatically |
| `snapshot_message_prefix` | `"[ingest]"` | Subject prefix for ingest snapshots |
| `include_diff_in_skill_context` | `false` | Skills read `git diff` for context |
| `tracked_globs` | `wiki/`, `raw/`, `CLAUDE.md`, `config.json` | What snapshots include |
| `lifecycle.phases` | `ingest`, `prepare`, `wiki`, `build`, `graph`, `research`, `config` | Phase to subject prefix |

## `research_loop`

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `false` | Allow `research-loop` |
| `tasks_file` | `"research-tasks.json"` | [Task file](./FILE-FORMATS.md#research-tasks), relative to the vault |
| `max_items_per_run` | `8` | Cap on items per task |
| `delay_seconds_between_fetches` | `1.0` | Pause between requests |

## `hooks.sound`

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `false` | Run a command after ingest or a research loop |
| `command` | `["afplay", "/System/Library/Sounds/Glass.aiff"]` | Argument list, run without a shell |
| `on_ingest`, `on_research_loop` | `true` | Which events run it |
| `timeout_seconds` | `30` | Kill after this long |
| `allow_arbitrary_command` | `false` | If `false`, only absolute paths to executables or known players run |

## `mcp`

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `true` | Allow the server to start |
| `transport` | `"stdio"` | `stdio` or `sse` (HTTP) |
| `host`, `port` | `127.0.0.1`, `8891` | HTTP listener |
| `search_backend` | `"fts5"` | `fts5`, `grep`, `chromadb` or `hybrid`. Also used by `llm-wiki search` |
| `hybrid_rrf_k` | `60` | Rank fusion constant for `hybrid` |
| `tools_mode` | `"full"` | `full`, `read_only` or `custom` |
| `tools_allowlist` | `[]` | Tool names for `custom` |
| `max_response_chars` | `500000` | Truncate tool results; `0` is unlimited |
| `read_page_max_chars` | `0` | Truncate `wiki_read_page`; `0` is off |
| `configure_allowlist` | `[]` | If non-empty, the only keys `wiki_configure` may write |
| `ingest_enabled` | `false` | Offer `wiki_ingest` |
| `allow_local_file_ingest` | `false` | Let `wiki_ingest` read host paths |
| `allow_force_security` | `false` | Allow `force_security` over MCP |
| `compile_enabled` | `false` | Offer `wiki_lint` and `wiki_compile` |
| `compile_allow_site` | `false` | Let `wiki_compile` rebuild the viewer |
| `benchmark_tool_enabled` | `false` | Offer the benchmark tools |
| `sse_require_loopback` | `true` | Refuse to bind a non-loopback host |
| `sse_token` | `""` | Bearer token for HTTP clients |
| `sse_allow_empty_token` | `false` | Allow write tools over HTTP without a token |
| `status_file_count_ttl_seconds` | `45` | Cache time for file counts in `wiki_status` |

## `knowledge_graph`

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `true` | Use the entity graph |
| `backend` | `"json"` | `json` or `sqlite` |
| `auto_update_on_ingest` | `true` | Rebuild after `ingest` |
| `entity_detection`, `fact_check_on_add` | `true` | Detect entities; check new facts against existing ones |
| `aliases` | `{}` | Spelling to canonical name, for example `{"OAuth2": "OAuth"}` |
| `allowed_predicates` | `[]` | If non-empty, `kg add` rejects other predicates, except the built-in ones (see `ontology_strict`) |
| `ontology_strict` | `false` | Stop allowing built-in predicates such as `is_a` and `uses`. The structural `mentions`, `links_to` and `tagged` are always allowed |

## `compile`

| Key | Default | Meaning |
|-----|---------|---------|
| `schema_required` | `false` | Check [page frontmatter](./FILE-FORMATS.md#wiki-page-frontmatter) |
| `require_sources`, `require_updated` | `false` | Require those fields |
| `fail_on_kg_conflicts` | `true` | Fail `compile` on conflicting facts |
| `extract_claims` | `true` | Write `outputs/claims.json` |
| `fail_on_uncited_claims` | `false` | Fail on claims with no source |
| `auto_stubs` | `false` | Write drafts to `outputs/stubs/` |

## `memory`

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `false` | Session memory |
| `dir` | `"raw/memory"` | Where session files go |
| `max_sessions` | `50` | Delete the oldest beyond this; `0` is unlimited |

## `layers`

| Key | Default | Meaning |
|-----|---------|---------|
| `wake_max_tokens` | `200` | Size of the `wake-up` context block |
| `l1_topic_bullets` | `8` | Topics listed in it |

## `storage`, `performance`

`storage.search_db`, `kg_db`, `kg_sqlite_db`, `chromadb_dir` and `metrics_db` name the index files. Paths must stay inside the vault.

`performance.sqlite` sets `journal_mode` (`wal`), `synchronous` (`normal`), `cache_size`, `mmap_size` and `busy_timeout`. `performance.chromadb` sets `collection_name`, `distance_fn`, `batch_size` and `embedding_model`. Change these only after measuring a problem.

## `metrics`, `benchmark`

`metrics.enabled` (default `false`) records operational metrics, capped by `metrics.max_file_size_mb`. `benchmark.*` is described in the [benchmark guide](../benchmarks/README.md#config).
