# Architecture

## Data flow (compiler)

```mermaid
flowchart TB
  subgraph vault [Vault]
    raw[raw/ evidence]
    wiki[wiki/ compiled]
    mem[raw/memory/ optional]
  end
  src[sources: files, URLs, APIs]
  CLI[bin/llm-wiki ingest]
  COMP[compile / wiki-ingest]
  GATES[validate lint schema]
  SEARCH[search + MCP]
  src --> CLI
  CLI --> raw
  raw --> COMP
  COMP --> wiki
  wiki --> GATES
  GATES --> SEARCH
  mem --> SEARCH
```

- Ingest writes evidence to `raw/`; wiki-ingest (in chat/skills) curates `wiki/`.
- `raw validate` skips `raw/memory/`; session files are still searchable (e.g. `scope=memory`).
- Benchmarks (`llm-wiki benchmark …`) exercise retrieval against the vault index; metrics go to `storage.metrics_db` (see [`benchmarks/README.md`](../benchmarks/README.md)).
