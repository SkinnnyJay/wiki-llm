---
description: Configure optional ingest integrations — Firecrawl, Playwright (headless browser), Brave Search, Perplexity, Twitter, PDF adapters, and more. Shows status, walks through setup, validates keys.
---

# Integrations wizard

For a full conversational wizard, follow `skills/wiki-setup/SKILL.md`. For fetch adapter **priority** when ingesting URLs, see **wiki-fetch**. This command lists CLI flows for keys and validation.

## Quick usage

```bash
llm-wiki integrations status
```

Each line shows the adapter id, `enabled=True|False`, then `ok` or what is missing.

## Full guided wizard

Follow **`skills/wiki-setup/SKILL.md`** (not model-invocable, so read the file) to configure, defer or disable each adapter in conversation. Where to get keys:

| Integration | What it enables | Sign-up |
|------------|----------------|---------|
| **Firecrawl** | Web pages as Markdown, including JS-rendered ones | https://firecrawl.dev/app/api-keys |
| **Playwright** | Headless Chromium via **`llm-wiki ingest playwright`** — same **`raw/`** markdown as **`url`**; no API key | `pip install playwright && playwright install chromium` (optional **Playwright MCP** in the editor is separate) |
| **Brave Search** | Web + news search with LLM-ready output, free tier | https://api.search.brave.com |
| **Perplexity** | AI research queries with source citations | https://www.perplexity.ai/settings/api |
| **Twitter/X** | Full thread fetch and search (public tweets need no key) | Browser DevTools → Cookies → `auth_token` |
| **Anthropic** | Claude Vision PDF extraction (~$0.02/page) | https://console.anthropic.com/settings/keys |
| **NewsAPI** | Not an ingest adapter; `wiki-research-news` calls it with `curl` | https://newsapi.org/register |

## Manual configuration

To enable/disable an integration in `llm-wiki/config.json`:

```json
"integrations": {
  "firecrawl": {
    "enabled": true,
    "api_key_env": "FIRECRAWL_API_KEY"
  }
}
```

To set a key for the current session:
```bash
export FIRECRAWL_API_KEY="fc-..."
```

To persist across sessions (add to `~/.zshrc`):
```bash
echo 'export FIRECRAWL_API_KEY="fc-..."' >> ~/.zshrc && source ~/.zshrc
```

For Claude Code: add to `~/.claude/settings.json` under the `"env"` key.

## Store a key

```bash
llm-wiki integrations set-key <adapter> <key>
```

Saves the key to `~/.claude/settings.json` and enables the adapter.

## Validate all integrations

```bash
llm-wiki integrations validate
```

Runs the local checks (environment variables, packages, binaries) for every adapter, enabled or not, and exits 1 if any reports a problem. It does not contact the services.

## Add a new integration manually

```bash
llm-wiki integrations wizard
```

Interactive terminal wizard: goes through every adapter and asks for missing keys.

## Arguments

$ARGUMENTS (e.g. which integration to focus in the wizard: `firecrawl`, `perplexity`, …)

## Smoke check

- **CLI:** Run the primary `llm-wiki` command(s) shown in this file; use a configured vault (`LLM_WIKI_VAULT` or `./llm-wiki`).
- **Prompt:** In Claude Code with this plugin loaded, run the matching `/llm-wiki:…` command (if any) and verify the first CLI step completes without errors.

