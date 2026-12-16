# Ingest adapters

Add a module under `adapters/` with an `Adapter` subclass ([`base.py`](base.py)) that defines:

- `id` and `label`
- `run(vault, cfg, argv) -> IngestResult`, writing through `emit_raw` ([`emit.py`](emit.py))
- `META = AdapterMeta(api_key_env=..., setup_hint=..., requires=..., notes=...)`, used by `integrations wizard` and `set-key`
- `CONFIG_SCHEMA`, the default values for `integrations.<id>` in `config.json`
- optionally `setup_checks(cls, cfg_slice) -> list[str]`, the warnings `integrations status` prints

Register the class in `adapters/__init__.py` `ADAPTERS`. If it reads a local path, add its id to `LOCAL_PATH_ADAPTER_IDS` in [`registry.py`](registry.py) so MCP gates it. Document it in [`docs/ADAPTERS.md`](../../docs/ADAPTERS.md).

Enable/disable in `llm-wiki/config.json` → `integrations.<id>.enabled`.

**Ingestion security** runs after a successful write when `ingestion_security.enabled` in config (`scripts/ingest/security.py`). **`llm-wiki security scan <file>`** re-runs heuristics without re-fetching.
