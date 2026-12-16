# Setting up a missing adapter

Do this only when the user wants the integration. Installs and keys are theirs to approve.

```bash
# Firecrawl CLI (or set FIRECRAWL_API_KEY for REST only)
npm install -g firecrawl-cli
firecrawl login --browser

# Playwright (no API key)
pip install playwright
playwright install chromium

# Twitter search and timelines (bird CLI; marked deprecated on npm, so it may stop working)
npm install -g @steipete/bird
```

API keys (`FIRECRAWL_API_KEY`, `PERPLEXITY_API_KEY`, `BRAVE_SEARCH_API_KEY`, `TWITTER_AUTH_TOKEN`): have the user run `llm-wiki integrations wizard`, which stores them in the `env` block of `~/.claude/settings.json`, or export them in their shell. Do not ask for key values in chat, and do not print them.

The adapter also needs `integrations.<id>.enabled: true` in `llm-wiki/config.json`. Then run `llm-wiki integrations status` to confirm.

Playwright MCP (optional, for interactive browsing) is separate from the vault MCP server.
