<!-- Full procedure for **wiki-extract-ecommerce**. Thin skill: `skills/wiki-extract-ecommerce/SKILL.md`. -->

# Wiki extract — ecommerce & auctions

Extracts structured product and pricing data from ecommerce and auction platforms into `raw/` for wiki ingestion. Use when:
- The user shares an Amazon, eBay, Etsy, or Shopify product URL.
- Researching pricing, sold comps, or market trends for a product category.
- "What does this sell for?", "find sold listings for X", "add this product to the wiki", "track prices for X".
- Auction research: lot descriptions, hammer prices, bidding history.

**Contents:** Step 1 — Identify the platform and URL type · Step 2 — Check adapter availability · Step 3 — Amazon · Step 4 — eBay · Step 5 — Etsy · Step 6 — Shopify · Step 7 — Auction houses · Step 8 — Write to raw/ with frontmatter · Troubleshooting

---

## Step 1 — Identify the platform and URL type

| URL pattern | Platform | Content type |
|-------------|----------|--------------|
| `amazon.com/dp/<ASIN>` or `/gp/product/<ASIN>` | Amazon | Product page |
| `amazon.com/s?k=<query>` | Amazon | Search results |
| `ebay.com/itm/<ID>` | eBay | Active listing |
| `ebay.com/sch/...&LH_Sold=1` | eBay | Sold listings (price history) |
| `ebay.com/b/<category>/<ID>` | eBay | Category browse |
| `etsy.com/listing/<ID>` | Etsy | Product listing |
| `etsy.com/shop/<name>` | Etsy | Shop page |
| `<store>.myshopify.com` or any Shopify store | Shopify | Storefront / product |
| `catawiki.com/l/<ID>` or `sothebys.com` etc. | Auction house | Lot description |

---

## Step 2 — Check adapter availability

Firecrawl is disabled in a new vault. If `llm-wiki integrations status` does not show it enabled and ready, ask the user to enable it or use `llm-wiki ingest url` (no JavaScript rendering).

```bash
llm-wiki integrations status
```

Ecommerce pages are heavily JavaScript-rendered, so use Firecrawl. The stdlib `url` adapter is enough for the Shopify JSON endpoints and sometimes eBay sold search; elsewhere it often returns a stub.

---

## Step 3 — Amazon

### Product page

```bash
ASIN="<B0XXXXXXXX>"
SLUG="amazon-$(printf '%s' "$ASIN" | tr '[:upper:]' '[:lower:]')"
RAW_REL="products/${SLUG}"   # relative to raw/ — pass to --out

# Fetch with Firecrawl (handles JS, extracts structured product data)
llm-wiki ingest firecrawl "https://www.amazon.com/dp/${ASIN}" \
  --out "${RAW_REL}/listing.md"
```

### Amazon search results (price survey)

```bash
QUERY="<search terms>"
llm-wiki ingest firecrawl \
  "https://www.amazon.com/s?k=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))" "$QUERY")" \
  --out "products/amazon-search-${QUERY// /-}.md"
```

---

## Step 4 — eBay

### Active listing

```bash
ITEM_ID="<eBay item ID>"
SLUG="ebay-${ITEM_ID}"
RAW_REL="products/${SLUG}"   # relative to raw/ — pass to --out

llm-wiki ingest firecrawl "https://www.ebay.com/itm/${ITEM_ID}" \
  --out "${RAW_REL}/listing.md"
```

### Sold listings (price history — most valuable for research)

Sold listings are the gold standard for actual market price. The URL filter `LH_Sold=1&LH_Complete=1` restricts results to completed, sold items.

```bash
QUERY="<search terms>"
ENCODED=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))" "$QUERY")

# eBay sold search URL
SOLD_URL="https://www.ebay.com/sch/i.html?_nkw=${ENCODED}&LH_Sold=1&LH_Complete=1&_sop=13"
# _sop=13 = sort by recently ended

llm-wiki ingest firecrawl "$SOLD_URL" \
  --out "products/ebay-sold-${QUERY// /-}.md"
```

Parse sold prices from the output:

```python
# scripts/.tmp/parse_ebay_sold.py  (mkdir -p scripts/.tmp first)
import re, sys, pathlib

text = pathlib.Path(sys.argv[1]).read_text()
# Find price patterns: "$XX.XX" or "US $XX.XX"
prices = re.findall(r'(?:US )?\$\s*([\d,]+\.?\d*)', text)
prices = [float(p.replace(',','')) for p in prices if float(p.replace(',','')) > 0]
if prices:
    print(f"Count:   {len(prices)}")
    print(f"Min:     ${min(prices):.2f}")
    print(f"Max:     ${max(prices):.2f}")
    print(f"Median:  ${sorted(prices)[len(prices)//2]:.2f}")
    print(f"Mean:    ${sum(prices)/len(prices):.2f}")
```

---

## Step 5 — Etsy

```bash
LISTING_ID="<Etsy listing ID>"
SLUG="etsy-${LISTING_ID}"
RAW_REL="products/${SLUG}"   # relative to raw/ — pass to --out

# Single listing
llm-wiki ingest firecrawl "https://www.etsy.com/listing/${LISTING_ID}" \
  --out "${RAW_REL}/listing.md"

# Shop page
SHOP_NAME="<shop name>"
llm-wiki ingest firecrawl "https://www.etsy.com/shop/${SHOP_NAME}" \
  --out "products/etsy-shop-$(printf '%s' "$SHOP_NAME" | tr '[:upper:]' '[:lower:]').md"
```

---

## Step 6 — Shopify

Shopify storefronts expose a machine-readable JSON API at `/products/<handle>.json` and `/products.json` (product catalog) — no Firecrawl needed.

```bash
STORE="<store-domain>"   # e.g. example.myshopify.com or customdomain.com
HANDLE="<product-handle>"

# Single product (no JS needed)
llm-wiki ingest url "https://${STORE}/products/${HANDLE}.json" \
  --out "products/shopify-${STORE//./-}-${HANDLE}.json"

# Full product catalog (paginated, up to 250 per page)
llm-wiki ingest url "https://${STORE}/products.json?limit=250" \
  --out "products/shopify-${STORE//./-}-catalog.json"
```

`ingest url` puts its own frontmatter and a `# Source` header before the JSON, so the script skips them. Save it as `scripts/.tmp/parse_shopify.py` (`mkdir -p scripts/.tmp` first):

```python
# scripts/.tmp/parse_shopify.py
import html, json, sys, pathlib

text = pathlib.Path(sys.argv[1]).read_text()
body = text[text.index('\n---\n', text.index('# Source')) + 5:]
data = json.loads(body)
p = data.get('product', data)  # handle both single and catalog

variants = p.get('variants', [])
prices = [float(v['price']) for v in variants if v.get('price')]

print(f"# {p['title']}")
print(f"\n{html.unescape(p.get('body_html') or '')[:500]}")
print(f"\n**Variants:** {len(variants)}")
if prices:
    print(f"**Price range:** ${min(prices):.2f} – ${max(prices):.2f}")
```

---

## Step 7 — Auction houses

For major auction houses (Sotheby's, Christie's, Heritage Auctions, Catawiki, Invaluable):

```bash
LOT_URL="<lot page URL>"
SLUG="<auction-house>-lot-<ID>"
RAW_REL="products/auctions/${SLUG}"   # relative to raw/ — pass to --out

llm-wiki ingest firecrawl "$LOT_URL" --out "${RAW_REL}/lot.md"
```

Key fields to extract and record in frontmatter:
- Lot number, estimate (low/high), hammer price, buyer's premium
- Auction date, auction house, sale name
- Condition report, provenance

---

## Step 8 — Write to raw/ with frontmatter

Add these keys to the frontmatter block `ingest` already wrote at the top of the file (for example `raw/products/<platform>-<slug>/listing.md`):

```yaml
---
title: "<Product/Lot Title>"
platform: amazon | ebay | etsy | shopify | sothebys | christies | heritage | catawiki | other
source_url: https://...
source_type: ecommerce_listing | auction_lot | sold_search
asin: "<ASIN>"                      # Amazon only
ebay_item_id: "<ID>"                # eBay only
etsy_listing_id: "<ID>"             # Etsy only
condition: new | used | refurbished | lot | unknown
price_listed: <N.NN>                # current asking price
currency: USD | GBP | EUR
sold_price: <N.NN>                  # if sold listing or auction result
estimate_low: <N.NN>                # auction only
estimate_high: <N.NN>               # auction only
hammer_price: <N.NN>                # auction only
buyers_premium_pct: <N>             # auction only
auction_date: YYYY-MM-DD            # auction only
auction_house: "<name>"             # auction only
seller: "<seller name or ID>"
fetched_date: YYYY-MM-DD
---
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Amazon returns CAPTCHA or robot check | The site is refusing automated access: stop, record it, and ask the user for their own copy |
| eBay sold search returns current listings | Ensure `LH_Sold=1&LH_Complete=1` are both in the URL |
| Etsy listing returns "page not found" | Listing may be sold out/inactive; check if it exists in browser |
| Shopify `/products.json` returns 404 | Store may have disabled the API; use Firecrawl on the storefront |
| Firecrawl returns < 200 words | Geo-block or login wall: record it as unavailable and tell the user |
| Auction lot shows "Sold: —" (no price) | Some houses hide hammer prices post-sale; check results archive separately |
| Price extraction misses prices | Prices may be in non-USD format; adjust regex in `parse_ebay_sold.py` |

---

## Done looks like

- **`raw/`** captures product or listing data with price/sold state when visible; bot-blocks and login walls are documented, not faked.

## Related skills

- **wiki-research-web** — for general product review articles or market analysis pages
- **wiki-research-news** — for news coverage of product launches or market trends
- **wiki-raw-prepare** — clean and restructure scraped product data before wiki ingestion

## Smoke check

- **CLI:** Run `llm-wiki integrations status` from the project root.
- **Prompt (maintainer test, not a step of this procedure):** Invoke this skill by name in Claude Code; complete Step 1 only and confirm expected CLI or file output.

