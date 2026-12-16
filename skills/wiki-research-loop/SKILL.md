---
name: wiki-research-loop
description: Run the batch tasks in research-tasks.json (HN front page, fixed URLs, saved searches) and merge the results into wiki/. Needs research_loop.enabled. Not for ad-hoc topics (wiki-research).
disable-model-invocation: true
context: fork
agent: research-runner
effort: high
---

# Research loop (batch tasks)

**Not** ad-hoc topic research — for a user **topic or question**, use **wiki-research** and **`/llm-wiki:research`**.

**Requires `research_loop.enabled: true`** in `llm-wiki/config.json`. If false, tell the user to enable it.

1. Load **`llm-wiki/research-tasks.json`** (or whatever **`research_loop.tasks_file`** points at — `.yaml` is supported and needs `pip install pyyaml`). Only the file named by `tasks_file` is read.
2. For each task with `run: true` (or user-specified id), respect **`max_items_per_run`** and **`delay_seconds_between_fetches`**.
3. Optional batching: **`llm-wiki research-loop`** runs `hackernews_top`, `fetch_urls`, `brave_search` and `search_multi` tasks from the JSON/YAML file (fields: [`FILE-FORMATS.md`](../../docs/FILE-FORMATS.md)); then apply **wiki-ingest** / **wiki-maintainer** for anything written to **`raw/`**.
4. Or use **`llm-wiki ingest`** (e.g. `hackernews`, `url`) directly to write into **`raw/`**; then apply **wiki-ingest** / **wiki-maintainer**.
5. Read [`references/hn-example.md`](references/hn-example.md) before HN fetches or scheduling, for Hacker News API usage and ethics (rate limits, ToS).

Do not scrape aggressively; prefer official APIs.

Optional: [`context-persona.md`](../references/context-persona.md) for ingest/tool alignment; `persona.name` in config (default **Gennie**).

## Done looks like

- **`research_loop.enabled: true`** confirmed (or user told how to enable it).
- Tasks loaded; delays and **`max_items_per_run`** respected; new files under **`raw/`**; **wiki-ingest** / **wiki-maintainer** applied for batch merge when requested.
- **`wiki/log.md`** updated for the loop run when non-trivial.

## Smoke check

- **CLI:** Run `llm-wiki integrations status` from the project root.
- **Prompt (maintainer test, not a step of this procedure):** Invoke this skill by name in Claude Code; complete Step 1 only and confirm expected CLI or file output.

