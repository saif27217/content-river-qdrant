# Free API Gems — Content River Stack

All 6 APIs verified live (May 2026). No auth required. Suitable for daily cron jobs.

## 1. OpenAlex — Paper metadata + abstracts ⭐

```bash
curl "https://api.openalex.org/works?search=lipid+metabolism&sort=publication_date:desc&filter=from_publication_date:2026-01-01,type:article"
```

- ✅ **Full abstracts** (reconstructed from `abstract_inverted_index`)
- ✅ No auth, no rate limit for reasonable use
- ✅ 250M+ works indexed (Crossref + ORCID + ROR)
- ✅ Polite pool with `mailto=` param for higher rate limits

**Why we use it over Crossref:** Crossref rarely returns abstracts (~5% of papers), OpenAlex returns ~70%.

## 2. Open Library — Book metadata + covers

```bash
curl -H "User-Agent: ContentRiver/1.0" "https://openlibrary.org/search.json?q=biochemistry&limit=1"
```

- ✅ Returns cover IDs → use `https://covers.openlibrary.org/b/id/{id}-M.jpg`
- ⚠️ **MUST set User-Agent** or you'll get 403

## 3. Advice Slip — Random advice of the day

```bash
curl "https://api.adviceslip.com/advice"
```

- ✅ Always returns valid JSON
- ✅ ~2000 curated advice slips
- ✅ Perfect for daily brief lead-in

## 4. DiceBear — Deterministic avatars

```bash
# Style: lorelei, avataaars, micah, bottts, fun-emoji, etc.
curl "https://api.dicebear.com/7.x/lorelei/svg?seed=cr-20260606" -o avatar.svg
```

- ✅ 30+ art styles
- ✅ Same seed = same avatar (perfect for daily deterministic images)
- ✅ SVG output → convert to PNG with `cairosvg` for Telegram

```python
import cairosvg
cairosvg.svg2png(url='avatar.svg', write_to='avatar.png', output_width=512, output_height=512)
```

## 5. Crossref — Backup metadata

```bash
curl "https://api.crossref.org/works?query.bibliographic=metabolomics&rows=5"
```

- ✅ 150M+ DOIs
- ✅ License: CC0
- ❌ Rarely has full abstracts (use OpenAlex first)

## 6. Bored API — Activity suggestions

```bash
curl "https://www.boredapi.com/api/activity"
```

- ⚠️ **Intermittent uptime** — has 503s
- ✅ Good fallback content source
- ✅ Has query params: `?type=diy&participants=2`

## Bonus: FakerAPI — Synthetic test data

```bash
curl "https://fakerapi.it/api/v1/persons?_quantity=5&_locale=en_IN"
```

- ✅ Generates fake users, products, addresses, credit cards
- ✅ Indian locale available (`en_IN`)
- ✅ Useful for RAG seed data

## Rate limits & etiquette

| API | Limit | Etiquette |
|---|---|---|
| OpenAlex | ~10 req/s | Add `mailto=you@email.com` for polite pool |
| Open Library | ~5 req/s | User-Agent required |
| Advice Slip | Unlimited | None |
| DiceBear | ~5 req/s | Cache by seed |
| Crossref | ~50 req/s | None |
| Bored API | ~1 req/s | None |
| FakerAPI | ~5 req/s | None |

## What didn't make the cut

- **Pexels / Pixabay / Unsplash** — Need API key. Worth adding for image-heavy briefs.
- **NASA APOD** — Daily-changing, can't rotate deterministically
- **Numbers API** — Trivia but no clinical relevance
- **Wikipedia REST** — `action=query` is more flexible
