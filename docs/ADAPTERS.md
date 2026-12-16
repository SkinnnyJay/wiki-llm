# Ingest adapters

An adapter fetches or converts one source into a Markdown file under `raw/`.

```bash
llm-wiki ingest --list
llm-wiki ingest <adapter> <source> [--out path/under/raw.md]
```

`--out` is relative to `raw/` and cannot leave it. These flags go before the adapter id: `--force` (run a disabled adapter and keep a file that would be blocked), `--tags a,b`, and `--force-security` (scan even if scanning is off). Example: `llm-wiki ingest --force --tags auth file notes.md`.

`llm-wiki integrations status` shows which adapters are enabled and what each one is missing. A new vault has `firecrawl`, `playwright`, `perplexity`, `twitter` and `brave` disabled; set `integrations.<id>.enabled` to `true` in `config.json`, or pass `--force`.

## After a file is written

`ingest` then hashes the content, scans it for prompt-injection patterns, adds tags, and rebuilds the knowledge graph.

If the scan says `suspected` and `ingestion_security.block_on_suspected` is on (the default), `ingest` exits 2. **The file stays in `raw/` with no `llm_wiki_security` frontmatter**, so nothing in it shows it was flagged. Read it, then either delete it or run the same command with `--force`, which keeps it and records the flag. `llm-wiki security scan <file>` repeats the check.

## Adapters

| Id | Source and options | Needs |
|----|--------------------|-------|
| `file` | `<path>` | Nothing |
| `url` | `<url>` | Nothing. No JavaScript rendering |
| `convo` | `<transcript.txt, .md or .jsonl>` | Nothing |
| `hackernews` | `[item id or URL]` `--limit 10` `--depth stories\|comments` `--comment-limit 12` | Nothing. Without an item it fetches top stories |
| `youtube` | `<video id or URL>` | `pip install youtube-transcript-api` |
| `playwright` | `<url>` `--timeout 90` | `pip install playwright && playwright install chromium` |
| `firecrawl` | `<url>` | `FIRECRAWL_API_KEY`, or the `firecrawl` CLI (`npm install -g firecrawl-cli`) |
| `brave` | `<query words>` `--mode web\|news\|llm-context\|answers` `--count N` `--freshness pd\|pw\|pm\|py` `--goggles` | `BRAVE_SEARCH_API_KEY`. Searches; it does not fetch a URL |
| `perplexity` | `<prompt>` or `--prompt-file F` `--model` | `PERPLEXITY_API_KEY` |
| `twitter` | `<tweet url>` `--thread`; `--search QUERY`; `--user HANDLE`; `--limit 20` | Single public tweets need nothing. Threads, search and timelines need the bird CLI (`npm install -g @steipete/bird`); search and timelines also need `TWITTER_AUTH_TOKEN` |

`llm-wiki integrations set-key <id> <key>` stores a key in `~/.claude/settings.json` and enables the adapter. Variables are listed in [ENV.md](./ENV.md).

## PDF adapters

| Id | Options | Needs |
|----|---------|-------|
| `pdf` | `--dpi 300` `--max-pages N` `--model ID` | `pip install pdf2image anthropic`, poppler, `ANTHROPIC_API_KEY`. Sends page images to the Anthropic API. See [ingest-pdf.md](../skills/references/ingest-pdf.md) |
| `pdf-marker` | `--max-pages N` and LLM options | `.venv-marker` with `marker-pdf`. Local. See [ingest-pdf-marker.md](../skills/references/ingest-pdf-marker.md) |
| `pdf-markitdown` | `--llm-service openai\|anthropic` `--llm-model` `--llm-prompt` | `pip install 'markitdown[pdf]'`. Digital PDFs only, not scans |
| `pdf-mineru` | `--backend pipeline\|vlm\|hybrid` `--lang CODE` `--max-pages N` | `.venv-mineru` (below) |

`ingest pdf` follows `pdf.default_adapter`, and switches to `pdf-marker` when the estimated Vision cost is above `pdf.max_cost_usd`.

The `.venv-marker` and `.venv-mineru` environments live in the root of the plugin checkout:

```bash
python3 -m venv .venv-mineru
.venv-mineru/bin/pip install uv
.venv-mineru/bin/uv pip install --python .venv-mineru/bin/python 'mineru[all]'
```

MinerU is a separate AGPL-3.0 program that you install yourself. If you ship a product that includes it, check what that licence requires.

## Over MCP

`wiki_ingest` is off until `mcp.ingest_enabled` is `true`. `file`, `convo` and the PDF adapters also need `mcp.allow_local_file_ingest`.

## Extract skills

The `wiki-extract-*` skills are agent procedures that use these adapters plus outside tools. Each [reference file](../skills/wiki-extract/SKILL.md) lists what it needs, for example `gh`, `yt-dlp`, Whisper, Calibre or `ebooklib`.

To write a new adapter, see [scripts/ingest/README.md](../scripts/ingest/README.md).
