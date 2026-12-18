"""Default values for every ``config.json`` key."""

from __future__ import annotations

from typing import Any

from lib import choices, config_keys, layout, text_formats
from lib.choices import BUILD_PHASE, COSINE, FILE, FTS5, FULL, INGEST_PHASE, JSON_FORMAT
from lib.environment import ANTHROPIC_API_KEY_ENV
from lib.layout import (
    CLAUDE_MD,
    CONFIG_FILE,
    KG_JSON_FILE,
    KG_SQLITE_FILE,
    MEMORY_REL_DIR,
    PLUGIN_NAME,
    RAW_PREFIX,
    WIKI_PREFIX,
)
from lib.text_formats import DEFAULT_PERSONA_NAME

DEFAULTS: dict[str, Any] = {
    "version": 1,
    config_keys.WIKI_ROOT: PLUGIN_NAME,
    "persona": {
        "name": DEFAULT_PERSONA_NAME,
    },
    "viewer": {
        "enabled": True,
        "port": 8765,
        "folder_labels": {},
        "og_base_url": "",
        "open_file_scheme": FILE,
    },
    "integrations": {},
    "git": {
        "enabled": False,
        "init_on_setup": False,
        "snapshot_after_ingest": False,
        "snapshot_after_build": False,
        "snapshot_message_prefix": INGEST_PHASE,
        "include_diff_in_skill_context": False,
        "tracked_globs": [WIKI_PREFIX, RAW_PREFIX, CLAUDE_MD, CONFIG_FILE],
        "lifecycle": {
            "phases": {
                "ingest": INGEST_PHASE,
                "prepare": "[prepare]",
                "wiki": "[wiki]",
                "build": BUILD_PHASE,
                "graph": "[graph]",
                "research": "[research]",
                "config": "[config]",
            }
        },
    },
    "research_loop": {
        "enabled": False,
        "max_items_per_run": 8,
        "tasks_file": "research-tasks.json",
        "delay_seconds_between_fetches": 1.0,
    },
    "ingestion_security": {
        "enabled": True,
        # Fail closed on suspected prompt injection.
        "block_on_suspected": True,
        "log_to_raw_frontmatter": True,
        "llm_triage": False,
    },
    "ingestion_tagging": {
        "enabled": True,
        "auto_detect": True,
        "llm_detect": False,
    },
    "ingestion_dedup": {
        "enabled": True,
        "block_on_duplicate": False,
    },
    "ingestion": {
        "max_download_bytes": 32 * 1024 * 1024,
    },
    "layers": {
        "wake_max_tokens": 200,
        "l1_topic_bullets": 8,
    },
    "graph": {
        "port": 8890,
        "tag_edges": True,
        "include_raw_nodes": True,
        "curated_by_edges": True,
    },
    "hooks": {
        "sound": {
            "enabled": False,
            "command": ["afplay", "/System/Library/Sounds/Glass.aiff"],
            "on_ingest": True,
            "on_research_loop": True,
            "timeout_seconds": 30,
            "allow_arbitrary_command": False,
        }
    },
    "pdf": {
        "default_adapter": "pdf",
        "max_cost_usd": 1.0,
    },
    "mcp": {
        "enabled": True,
        "transport": "stdio",
        "port": 8891,
        "host": text_formats.LOOPBACK_HOST,
        "search_backend": FTS5,
        "hybrid_rrf_k": 60,
        "tools_mode": FULL,
        "tools_allowlist": [],
        "max_response_chars": 500000,
        "read_page_max_chars": 0,
        # Empty allowlist: deny mcp.*/security.*/storage.*/hooks.* and path-bearing keys
        "configure_allowlist": [],
        "benchmark_tool_enabled": False,
        "ingest_enabled": False,
        "compile_enabled": False,
        "compile_allow_site": False,
        # Allow wiki_ingest local-path adapters (file/pdf-*/convo); default off: host path read
        "allow_local_file_ingest": False,
        "allow_force_security": False,
        "sse_require_loopback": True,
        "sse_token": "",
        # Allow empty sse_token on non-loopback (insecure; default false)
        "sse_allow_empty_token": False,
        "status_file_count_ttl_seconds": 45,
    },
    "knowledge_graph": {
        "enabled": True,
        "backend": JSON_FORMAT,
        "auto_update_on_ingest": True,
        "entity_detection": True,
        "fact_check_on_add": True,
        "aliases": {},
        "allowed_predicates": [],
        "ontology_strict": False,
    },
    "compile": {
        "schema_required": False,
        "require_sources": False,
        "require_updated": False,
        "fail_on_kg_conflicts": True,
        "extract_claims": True,
        "fail_on_uncited_claims": False,
        "auto_stubs": False,
    },
    "memory": {
        "enabled": False,
        "dir": MEMORY_REL_DIR,
        "max_sessions": 50,
    },
    "storage": {
        "search_db": ".search.sqlite3",
        "kg_db": KG_JSON_FILE,
        "kg_sqlite_db": KG_SQLITE_FILE,
        "chromadb_dir": ".chromadb",
        "metrics_db": ".metrics.jsonl",
    },
    "performance": {
        "sqlite": {
            "journal_mode": "wal",
            "synchronous": "normal",
            "cache_size": -8192,
            "mmap_size": 67108864,
            "busy_timeout": 5000,
        },
        "chromadb": {
            "collection_name": "wiki_pages",
            "distance_fn": COSINE,
            "batch_size": 100,
        },
    },
    "metrics": {
        "enabled": False,
        "max_file_size_mb": 50,
    },
    "benchmark": {
        "enabled": True,
        "compress_method": "raw",
        "data_cache_dir": layout.BENCHMARK_CACHE_DIR,
        "results_dir": ".benchmarks",
        "auto_record_metrics": True,
        "append_repo_runs_jsonl": False,
        "repo_runs_jsonl_path": "docs/memory/benchmarks/metrics/runs.jsonl",
        "write_run_sidecar": True,
        "debug_rerank": False,
        "search": {
            "backend": FTS5,
            "hybrid_enabled": False,
            "hybrid_k": 60,
            "prf_rrf": True,
            "tfidf_rrf": True,
            "tfidf_head_tail": True,
            "tfidf_max_chars": 80000,
            "tfidf_rrf_weight": 1.0,
            "or_late_rrf_weight": 0.15,
            "rrf_boost_or": 2,
            "and_rrf": True,
            "final_borda": False,
            "refine_head_lexical": False,
            "refine_head_n": 40,
            "dual_fts_rrf": False,
            "lexical_rrf": False,
            "rerank_enabled": False,
            "rerank_top_n": 80,
            "rerank_llm": {
                "enabled": False,
                "benchmark_auto": False,
                "provider": "anthropic",
                "invoke": choices.AUTO,
                "model": "claude-sonnet-4-6",
                "api_key_env": ANTHROPIC_API_KEY_ENV,
                "max_candidates": 80,
                "max_chars": 3600,
                "max_picks": 5,
                "excerpt_mode": "head_tail",
                "cli_argv": None,
                "cli_timeout_s": 180,
                "fuse_original_rrf": True,
                "fuse_original_weight": 0.35,
                "fuse_rrf_k": 60,
                "invoke_when": "always",
                "adaptive_head": 5,
                "adaptive_lookback": 24,
                "adaptive_tail_margin": 0.12,
                "adaptive_min_head_lex": 3.5,
                "adaptive_max_chars": 12000,
                "adaptive_confidence_threshold": 0.5,
                "parallel_workers": 1,
                "persistent_cli_pool": False,
                "persistent_pool_size": 4,
                "session_dedup": False,
                "cross_encoder_model": "mixedbread-ai/mxbai-rerank-large-v1",
            },
        },
        "steno": {
            "vowel_drop_min_length": 5,
            "preserve_quoted": True,
            "custom_abbreviations": {},
        },
        "prune": {"removal_percentile": 30},
        "extract": {"max_entities": 5, "max_topics": 3},
        "compact": {"keep_percentile": 60, "min_sentence_score": 0.3},
        "peers": {
            "cache_dir": "~/.cache/llm-wiki-benchmarks/peers",
            "strict": False,
        },
    },
}
