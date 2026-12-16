<!-- Full procedure for **wiki-extract-linkedin**. Thin skill: `skills/wiki-extract-linkedin/SKILL.md`. -->

# Wiki extract — LinkedIn

Brings LinkedIn company pages, job listings, and posts into `raw/`, from public pages or the user's own export only, for wiki ingestion. Use when:
- Researching a company's public profile, team size, or recent posts.
- Capturing job listing data for market research.
- "Get LinkedIn data for company X", "what does Y's LinkedIn say?", "capture this job listing".

Use only pages that are readable without logging in, or content the user exported or copied from their own session. If a page shows a login wall or blocks the fetch, stop there; do not try cached copies, mirrors, or other ways around it.

**Contents:** Step 1 — Identify the URL type · Step 2 — Fetch the public page · Step 3 — Job listings · Step 4 — The user's own export (highest fidelity) · Step 5 — Supplement with better sources · Step 6 — Write to raw/ with frontmatter · Troubleshooting

---

## Step 1 — Identify the URL type

| URL pattern | Content |
|-------------|---------|
| `linkedin.com/company/<slug>` | Company overview (employees, description, posts) |
| `linkedin.com/company/<slug>/jobs` | Job listings for the company |
| `linkedin.com/in/<person-slug>` | Person profile (public fields only) |
| `linkedin.com/posts/<id>` | Single post |
| `linkedin.com/jobs/view/<id>` | Single job listing |

---

## Step 2 — Fetch the public page

Firecrawl is disabled in a new vault. If `llm-wiki integrations status` does not show it enabled and ready, ask the user to enable it or use `llm-wiki ingest url` (no JavaScript rendering).

```bash
COMPANY_SLUG="<company-name>"
VAULT="${LLM_WIKI_VAULT:-$PWD/llm-wiki}"
RAW_REL="companies/${COMPANY_SLUG}/linkedin"   # relative to raw/ — pass to --out
OUT_DIR="${VAULT}/raw/${RAW_REL}"              # absolute — for direct shell reads/writes
mkdir -p "$OUT_DIR"

llm-wiki ingest firecrawl \
  "https://www.linkedin.com/company/${COMPANY_SLUG}/" \
  --out "${RAW_REL}/company.md"

wc -w "${OUT_DIR}/company.md"
```

If the result is a login wall or under 300 words, note `linkedin_blocked: true` and go to Step 4 or Step 5.

---

## Step 3 — Job listings

Public job listings can be fetched one at a time:

```bash
JOB_ID="<job listing ID>"
llm-wiki ingest firecrawl \
  "https://www.linkedin.com/jobs/view/${JOB_ID}/" \
  --out "${RAW_REL}/job-${JOB_ID}.md"
```

---

## Step 4 — The user's own export (highest fidelity)

If the page is not public and the content matters:

1. Ask the user to visit the LinkedIn page in their browser.
2. Ask them to copy the full page text (Ctrl+A, Ctrl+C) and paste it into a file:
   ```bash
   # User pastes content into:
   nano "${OUT_DIR}/company-manual.txt"
   ```
3. Then run **wiki-raw-prepare** to clean and structure the pasted text.

For job listings: LinkedIn's "Save as PDF" or browser print-to-PDF also works well.

---

## Step 5 — Supplement with better sources

LinkedIn is often redundant with cleaner sources. Check these first:

| If you need... | Better source |
|----------------|---------------|
| Employee count, funding, investors | **wiki-extract-crunchbase** |
| Company description, products | Company website → **wiki-research-web** |
| Recent company news | **wiki-research-news** |
| Job role patterns / hiring trends | Direct career page scrape → **wiki-research-web** |
| Founder background | Wikipedia → **wiki-extract-wikipedia** |

Only use this skill if the user specifically needs LinkedIn-sourced data (e.g. current open roles, LinkedIn-specific post content).

---

## Step 6 — Write to raw/ with frontmatter

Output path: `raw/companies/<slug>/linkedin/index.md`

```yaml
---
title: "<Company Name>"
source_url: https://www.linkedin.com/company/<slug>/
source_type: linkedin_company
linkedin_slug: "<slug>"
linkedin_blocked: false | true    # true if the page is not publicly readable
fetch_method: public_page | user_export
employees_range: "<1-10|11-50|51-200|201-500|501-1000|1001-5000|5001-10000|10001+>"
industry: "<industry>"
headquarters: "<City, Country>"
founded: YYYY
fetched_date: YYYY-MM-DD
---
```

For person profiles:

```yaml
---
title: "<Full Name>"
source_url: https://www.linkedin.com/in/<slug>/
source_type: linkedin_person
linkedin_slug: "<slug>"
linkedin_blocked: false | true
current_title: "<title>"
current_company: "<company>"
fetched_date: YYYY-MM-DD
---
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Login wall or "Join LinkedIn" page | Not public; note `linkedin_blocked: true` and ask the user for their own export |
| Person profile is private | Do not fetch; use only what the user exports |
| Job listing expired | Job may have been removed; note `status: expired` in frontmatter |

---

## Done looks like

- **Public-only** content captured; private/profile gaps called out in frontmatter.
- User informed when their own export is required.

## Related skills

- **wiki-extract-crunchbase** — almost always a better source for company facts; try this first
- **wiki-extract-wikipedia** — for well-known companies with Wikipedia articles
- **wiki-research-news** — for recent news about the company or person
- **wiki-research-web** — for company website, blog, and career page
- **wiki-raw-prepare** — clean and restructure scraped content before wiki ingestion

## Smoke check

- **CLI:** Run `llm-wiki integrations status` from the project root.
- **Prompt (maintainer test, not a step of this procedure):** Invoke this skill by name in Claude Code; complete Step 1 only and confirm expected CLI or file output.

