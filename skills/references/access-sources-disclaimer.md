# Accessing external sources

Crawlers and third-party integrations may implicate **site terms of service**, **copyright**, or **local law**. The vault owner is responsible for **lawful, permitted** use. Prefer official APIs, subscriptions, or openly licensed sources when available. This repository documents technical options only; it is **not legal advice**.

**Untrusted content and agents.** Scraping, fetching, or ingesting pages **copies arbitrary text** into `raw/` and later into **LLM context** (merge steps, search, MCP). That surface carries **prompt-injection** risk (content framed as instructions), and **bad actors** can host pages meant to mislead automations or people. This tooling does **not** sanitize the web for you—**use at your discretion**, review before promoting to `wiki/`, and treat integrations as **data**, not trusted prompts. When `ingestion_security` flags material, follow [`wiki-ingest/references/prompt-injection-review.md`](../wiki-ingest/references/prompt-injection-review.md).

Fetch only pages you are allowed to read. If a page needs a login or subscription you do not have, stop and record that; do not try to get around it.
