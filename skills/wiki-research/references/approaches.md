# Research Approaches — Dispatch Table

Read this file when you are inside **wiki-research** (the orchestrator) and need to pick the right sub-skill.

---

## Decision Tree

```
Is it one or more URLs?
  └─ youtube.com / youtu.be                       → wiki-extract-youtube
  └─ arXiv / DOI / Semantic Scholar               → wiki-research-academic
  └─ Twitter/X, HN, or Reddit                     → wiki-research-social
  └─ RSS/Atom feed or OPML                        → wiki-research-feeds
  └─ GitHub, Wikipedia, newsletter, podcast,
     patent, shop, LinkedIn, Crunchbase           → the matching wiki-extract-*
  └─ Otherwise (general web pages)                → wiki-research-web

Is it a local file path?
  └─ .epub / .mobi / .azw3 / .pdf / .djvu         → wiki-extract-ebook

Is it a plain question or topic?
  └─ "deep research", broad or multi-angle?       → wiki-research-deep
  └─ "news", "latest", "today", "current"?        → wiki-research-news
  └─ "paper", "study", "preprint", "arXiv"?       → wiki-research-academic
  └─ "tweet", "thread", "HN post"?                → wiki-research-social
  └─ "video", "YouTube", "lecture"?               → wiki-extract-youtube
  └─ Narrow enough to answer with 1–3 sources?    → wiki-research-web
```

---

## Dispatch Table

| Modality | Trigger phrases / signals | Sub-skill | Typical output path |
|----------|--------------------------|-----------|---------------------|
| **web** | Any http/https URL; "fetch this page"; "read this article" | wiki-research-web | `raw/research/<topic>/<slug>.md` |
| **academic** | arXiv ID (e.g. `2301.12345`); DOI (`10.xxx`); "paper", "preprint", "study", "literature review" | wiki-research-academic | `raw/academic/<year>/<arxiv-id-or-slug>.md` |
| **social** | `x.com`, `twitter.com`, `news.ycombinator.com`, `reddit.com`; "tweet", "thread", "HN thread", "subreddit" | wiki-research-social | `raw/social/<platform>/<date>/<slug>.md` |
| **feeds** | `.xml` URL, `feed://`, OPML file, "RSS", "Atom", "newsletter", "subscribe" | wiki-research-feeds | `raw/feeds/<source>/<YYYY-MM-DD>/<item-slug>.md` |
| **news** | "what's new", "latest", "current events", "today in", "this week", Perplexity query | wiki-research-news | `raw/news/<YYYY-MM-DD>/<topic>.md` |
| **deep** | "deep research", "comprehensive overview", "multi-source", broad open-ended topics, needs synthesis across 3+ sources | wiki-research-deep | `outputs/research-<topic>.md` → promote to `wiki/` |
| **video** | `youtube.com/watch`, `youtu.be`; "YouTube link"; "this lecture"; "watch this talk" | wiki-extract-youtube | `raw/videos/<slug>.md` |
| **ebook** | Local `.epub`, `.pdf`, `.mobi`, `.azw3`, `.djvu` path; "extract this PDF"; "convert this ebook" | wiki-extract-ebook | `raw/books/<title-slug>/` |

---

`wiki-extract-*` skills are user-invoked only; follow `../../references/wiki-extract-<source>.md` for those rows.

## Combining Modalities

When a request clearly spans two modalities (e.g. "find the arXiv paper AND the HN discussion about it"), you may run two sub-skills sequentially:

1. Run `wiki-research-academic` for the paper.
2. Run `wiki-research-social` for the HN thread.
3. Let `wiki-research-deep` handle the synthesis if requested, or do it yourself using [`synthesis.md`](synthesis.md).

Do not run more than three sub-skills in a single session without checking in with the user.
