# File formats

## Wiki page frontmatter

Frontmatter is optional. `llm-wiki validate --schema`, `lint --schema` and `compile --schema` check it, as does `lint` when `compile.schema_required` is `true`.

```yaml
---
title: OAuth in the API
updated: 2026-01-15
last_verified: 2026-01-15
confidence: 0.8
sources:
  - raw/notes/auth-notes.md
stale_after: 90
review_required: false
tags: [auth]
---
```

| Field | Rule |
|-------|------|
| `sources` (or `llm_wiki_sources`) | Required by `compile --schema`, and by the other checks when `compile.require_sources` is `true` (default `false`) |
| `updated` or `last_verified` | Required when `compile.require_updated` is `true` |
| `confidence` | Number from 0 to 1 |
| `review_required` | Boolean |
| `stale_after` | Days. `lint` reports the page as stale once that many days have passed since `last_verified`, `updated`, or the file's modification time |

`index.md`, `log.md`, `overview.md`, `hints.md`, `hot.md`, `MEMORY.md`, `SOUL.md`, `CRITICAL_FACTS.md` and `CLAUDE.md` are not checked. The parser reads only simple `key: value` lines and lists, not full YAML.

## Research tasks

`llm-wiki research-loop` reads `research-tasks.json` in the vault (or the file named by `research_loop.tasks_file`; `.yaml` needs `pip install pyyaml`). It needs `research_loop.enabled: true`. Only tasks with `"run": true` run.

```json
{
  "tasks": [
    {"id": "hn", "source": "hackernews_top", "run": true, "depth": "stories"},
    {"id": "docs", "source": "fetch_urls", "run": false, "urls": ["https://example.com/a"]},
    {"id": "news", "source": "search_multi", "run": false, "query": "oauth pkce"}
  ]
}
```

| `source` | Fields |
|----------|--------|
| `hackernews_top` | `depth` (`stories` or `comments`), `output_prefix` |
| `fetch_urls` | `urls` (list), `output_prefix` |
| `brave_search` | `query`, `mode`, `count`, `freshness`, `goggles`, `output_prefix` |
| `search_multi` | `query`, `providers` (any of `brave`, `perplexity`, `hackernews`; omit to use every enabled one with a key), `count`, `brave_mode`, `output_prefix` |

`llm-wiki research-loop --dry-run` lists what would run; `--task ID` runs one.

## Knowledge tests

`llm-wiki knowledge-test --file tests.json` checks that compiled pages still say what you expect.

```json
{
  "tests": [
    {"id": "auth", "path": "topics/auth.md", "contains": "PKCE", "absent": ["implicit flow"]}
  ]
}
```

`path` is relative to `wiki/`; without it, all wiki pages are searched. `contains` and `absent` take a string or a list, matched as exact substrings. Without `--file`, the command looks for `knowledge-tests.json` in the vault, then in `outputs/`, then uses the plugin's [example](../examples/knowledge-tests.json).
