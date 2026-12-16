---
name: wiki-research-social
description: Fetch Twitter/X tweets and threads, Hacker News discussions or Reddit posts into raw/social/. Use inside wiki-research for those URLs or community reaction to a topic. Not for research-tasks.json batches (wiki-research-loop).
user-invocable: false
---

# Wiki research — social

Fetch social and community content into `raw/social/`.

---

## Step 1 — Identify the platform

| Input signal | Platform | Command |
|-------------|----------|---------|
| `x.com`, `twitter.com` URL or "tweet"/"thread" | Twitter/X | `llm-wiki ingest twitter` |
| `news.ycombinator.com` URL, HN item ID, "HN thread", "Show HN" | Hacker News | `llm-wiki ingest hackernews` |
| `reddit.com` URL, "subreddit", "Reddit post" | Reddit | Firecrawl on `old.reddit.com` |
| Keyword search ("what are people saying about X") | Multiple | Run HN search + Twitter search |

---

## Step 2 — Twitter/X

A new vault ships `integrations.twitter.enabled: false`, so every command here, including a single public tweet, fails until the user enables it. The bird CLI package is marked deprecated on npm; if it is missing, use the single-tweet path.

**Single tweet (zero-config, public):**
```bash
llm-wiki ingest twitter https://x.com/<user>/status/<id> \
  --out social/twitter/<YYYY-MM-DD>/<user>-<id>.md
```

**Full thread (requires bird CLI; without it only the single tweet is fetched):**
```bash
llm-wiki ingest twitter https://x.com/<user>/status/<id> --thread \
  --out social/twitter/<YYYY-MM-DD>/<user>-thread-<id>.md
```

**Keyword search (requires bird CLI + `TWITTER_AUTH_TOKEN`):**
```bash
llm-wiki ingest twitter --search "<query>" --limit 20 \
  --out social/twitter/<YYYY-MM-DD>/search-<slug>.md
# Good query patterns:
# "AI agents" lang:en -is:retweet since:<YYYY-MM-DD>
# from:<handle> filter:links
```

**User timeline (requires bird CLI + `TWITTER_AUTH_TOKEN`):**
```bash
llm-wiki ingest twitter --user @<handle> --limit 50 \
  --out social/twitter/<YYYY-MM-DD>/<handle>-timeline.md
```

**Required frontmatter.** `ingest` already wrote a frontmatter block at the top of the file. Add these keys inside that block; a second `---` block is read as body text.

```yaml
source_type: social
platform: twitter
post_id: "<tweet-id>"
author: "@handle"
posted_date: YYYY-MM-DD
thread: true | false
```

---

## Step 3 — Hacker News

**Thread by URL:**
```bash
llm-wiki ingest hackernews "https://news.ycombinator.com/item?id=<ID>" --depth comments \
  --out social/hn/<YYYY-MM-DD>/<id>-<slug>.md
```

**Thread by item ID:**
```bash
llm-wiki ingest hackernews <ID> --depth comments \
  --out social/hn/<YYYY-MM-DD>/<id>.md
```

**Search for HN threads on a topic (Algolia API):**
```bash
curl "https://hn.algolia.com/api/v1/search?query=<QUERY>&tags=story&hitsPerPage=5" \
  | python3 -c "import json,sys; [print(h['url'],h['objectID']) for h in json.load(sys.stdin)['hits']]"
# Then fetch each thread ID individually
```

**Required frontmatter.** `ingest` already wrote a frontmatter block at the top of the file. Add these keys inside that block; a second `---` block is read as body text.

```yaml
source_type: social
platform: hackernews
post_id: "<hn-item-id>"
hn_url: https://news.ycombinator.com/item?id=<id>
posted_date: YYYY-MM-DD
score: <points>           # if available
```

See [`hn-example.md`](../wiki-research-loop/references/hn-example.md) for HN API ethics and rate limits.

---

## Step 4 — Reddit

Reddit does not require an API key for public posts via `old.reddit.com`.

**Single post with comments:**
```bash
# Plain-text JSON (no auth needed)
curl "https://old.reddit.com/r/<subreddit>/comments/<id>/<slug>.json?limit=100" \
  -H "User-Agent: wiki-llm-research/1.0" \
  -o /tmp/reddit-<id>.json

# Or fetch readable HTML via Firecrawl:
llm-wiki ingest firecrawl "https://old.reddit.com/r/<subreddit>/comments/<id>/<slug>/" \
  --out social/reddit/<YYYY-MM-DD>/r-<subreddit>-<id>.md
```

**Top posts from a subreddit:**
```bash
curl "https://old.reddit.com/r/<subreddit>/top.json?t=week&limit=10" \
  -H "User-Agent: wiki-llm-research/1.0" | python3 -c \
  "import json,sys; [print(p['data']['url']) for p in json.load(sys.stdin)['data']['children']]"
```

**Required frontmatter.** `ingest` already wrote a frontmatter block at the top of the file. Add these keys inside that block; a second `---` block is read as body text.

```yaml
source_type: social
platform: reddit
subreddit: "<name>"
post_id: "<reddit-id>"
reddit_url: https://old.reddit.com/r/<subreddit>/comments/<id>/
posted_date: YYYY-MM-DD
```

---

## Step 5 — Deduplication

Before writing each file, check for existing ingests of the same post:

```bash
grep -r "post_id: \"<id>\"" raw/social/
```

If found and the existing file is recent, skip and log `[SKIP] duplicate: raw/social/...`.

---

## Step 6 — Evaluate and return to orchestrator

Run each file through [`source-eval.md`](../wiki-research/references/source-eval.md). Social content often scores lower on authority (tier 3) — this is expected; adjust expectations accordingly.

Then return to **wiki-research** Step 3 (post-process).

---

## Done looks like

- Platform identified; content under **`raw/social/`** (or agreed path); dedup applied.
- **source-eval** run; orchestrator post-process handles **wiki-ingest**.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| fxTwitter returns empty | Tweet is deleted or private; report it as unavailable |
| bird CLI not found | `npm install -g @steipete/bird` or use `llm-wiki integrations wizard` |
| `TWITTER_AUTH_TOKEN` missing | It is the user's X session cookie: ask them to export it in their shell; do not ask them to paste it into chat |
| HN item 404 | Check item ID; item may have been flagged/deleted |
| Reddit 403 or login page | Stop and record the post as unavailable |
| Reddit 429 | Add `User-Agent` header; wait 10s between requests |
| Reddit post is [removed] | Note as `[REMOVED]` in frontmatter; do not ingest placeholder text |

---

## Smoke check

- **CLI:** Run `llm-wiki integrations status` from the project root.
- **Prompt (maintainer test, not a step of this procedure):** Invoke this skill by name in Claude Code; complete Step 1 only and confirm expected CLI or file output.

