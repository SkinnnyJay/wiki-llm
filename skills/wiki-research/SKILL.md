---
name: wiki-research
description: Research a question, topic or set of URLs. Picks a fetch strategy, saves sources to raw/ and merges cited findings into wiki/.
when_to_use: Use when ad-hoc research should end up in the wiki. Not for a raw/-only fetch (wiki-fetch) or research-tasks.json batches (wiki-research-loop).
argument-hint: "<topic, URL, or question>"
---

# Wiki research (orchestrator)

## Pre-flight check

Before classifying the request, verify the vault is ready. If **`llm-wiki/.agent-memory.md`** exists, skim **Pitfalls** and **Preferences** (**wiki-learn**) before heavy research. If **`memory.enabled`**, optionally **`llm-wiki memory recall "<topic>"`** to see whether past sessions covered this topic (**wiki-session-memory**).

```bash
python3 -c "
import json, os, pathlib, sys
p = pathlib.Path(os.environ.get('LLM_WIKI_VAULT') or 'llm-wiki') / 'config.json'
if not p.exists():
    print('PRE_FLIGHT: FAIL — config.json not found')
    sys.exit(1)
meta = json.loads(p.read_text()).get('_meta', {})
if not meta.get('setup_completed'):
    print('PRE_FLIGHT: WARN — setup not completed')
else:
    print('PRE_FLIGHT: OK')
"
```

**On `FAIL`:** Stop. Offer to run **wiki-setup** now:
> The llm-wiki vault is not initialized. Would you like me to run the setup wizard?
> - `[1]` Yes — run wiki-setup
> - `[2]` No — cancel

**On `WARN`:** Inform the user and ask:
> The vault exists but setup hasn't been completed. Some integrations may not work.
> - `[1]` Continue anyway
> - `[2]` Run wiki-setup first

**On `OK`:** Proceed directly to Step 1.

See [`preflight.md`](../references/preflight.md) for the full pre-flight pattern and integration-specific checks.

---

## Step 1 — Classify the request

Read `$ARGUMENTS` (or the user's message) and assign a **primary modality**:

| Signal | Modality | Sub-skill to invoke |
|--------|----------|---------------------|
| A URL (http/https) | web page | **wiki-research-web** |
| arXiv ID, DOI, "paper", "study", "preprint" | academic | **wiki-research-academic** |
| Twitter/X link, HN link, "thread", "tweet", Reddit URL | social | **wiki-research-social** |
| "feed", "RSS", OPML, newsletter URL | feeds | **wiki-research-feeds** |
| "news", "latest", "current events", "what happened" | news | **wiki-research-news** |
| Broad topic needing multiple passes / "deep research" | deep | **wiki-research-deep** |
| YouTube URL (`youtube.com`, `youtu.be`) | video | **wiki-extract-youtube** |
| Local `.epub`, `.pdf`, `.mobi`, `.azw3`, `.djvu` file | ebook | **wiki-extract-ebook** |
| GitHub, Wikipedia, newsletter, podcast, patent, shop, LinkedIn or Crunchbase URL | source-specific | the matching **wiki-extract-*** (table in [`wiki-extract`](../wiki-extract/SKILL.md)) |

Check the specific rows before the generic URL row. When ambiguous, default to **wiki-research-web** for URLs and **wiki-research-deep** for open-ended topics.

---

## Step 2 — Dispatch to sub-skill

Invoke the matched `wiki-research-*` sub-skill and follow it, passing on `$ARGUMENTS` and the vault context.

The `wiki-extract-*` skills are user-invoked only (`disable-model-invocation`). When the route is an extractor, read [`../references/wiki-extract-<source>.md`](../references/) and follow it directly.

Reference files, read when the step needs them:
- [`approaches.md`](references/approaches.md): decision tree for unclear routing
- [`query-design.md`](references/query-design.md): building queries per modality
- [`source-eval.md`](references/source-eval.md): scoring, dedup, prompt-injection handling
- [`synthesis.md`](references/synthesis.md): merging multi-source findings into wiki pages

---

## Step 3 — Post-process

Runs after every sub-skill, with one exception. If **wiki-research-deep** returned `PENDING USER REVIEW`, do not write to `wiki/` yet: validate the raw files, show the user the draft path and the reason, and wait. Merge only after they approve.

1. **Validate raw files** — `llm-wiki raw validate <path-under-raw>` for each new file
2. **Merge into wiki** — invoke **wiki-ingest** and **wiki-maintainer**
3. **Log** — append `wiki/log.md`:
   ```
   ## [YYYY-MM-DD] research | <short topic>
   - Modality: <web|academic|social|feeds|news|deep>
   - Sources: <paths under raw/>
   - Pages touched: <wiki/ paths>
   - Open questions: …
   ```
4. **Optional git snapshot** — `llm-wiki git snapshot -m "research: <topic> [ingest]" --phase ingest` then `--phase wiki` after merge (if `git.enabled`)

---

## Done looks like

- Pre-flight **OK** (or user explicitly continued after **WARN**).
- A draft pending user review is done when the user has its path and the reason, with nothing written to **`wiki/`**. Otherwise:
- Sub-skill completed; **`llm-wiki raw validate`** run on new **`raw/`** files; **wiki-ingest** and **wiki-maintainer** applied; **`wiki/log.md`** has a dated **`research | …`** entry with modality, sources, pages touched, and open questions.
- Optional: vault git snapshots with phase tags when **`git.enabled`**.

## Artifacts

| Layer | Use |
|-------|-----|
| `raw/` | Evidence: fetched text, URLs in body or frontmatter. Do not alter provenance. |
| `wiki/` | Curated synthesis with `[[wikilinks]]` and `raw/` citations. |
| `outputs/` | Scratch drafts for deep research; promote to `wiki/` only after review. |

---

## Related skills

- **wiki-ingest**, **wiki-maintainer**: merge `raw/` into `wiki/` and keep it consistent
- **wiki-raw-prepare**: clean structurally broken markdown in `raw/`
- **wiki-session-memory**: recall past sessions on the topic

Optional: [`context-persona.md`](../references/context-persona.md) and `persona.name` in `llm-wiki/config.json` (default **Gennie**).

## Smoke check

- **CLI:** Run `llm-wiki integrations status` from the project root.
- **Prompt (maintainer test, not a step of this procedure):** Invoke this skill by name in Claude Code; complete Step 1 only and confirm expected CLI or file output.

