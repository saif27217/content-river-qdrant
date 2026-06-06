# AGENTS.md — Content River Qdrant

> **Purpose:** This file is the canonical skill document for the `content-river-qdrant` repository. If you are an AI agent (LLM, coding agent, cron-driven agent, etc.) and you have been asked to operate, modify, debug, or extend this project, **read this file first**. It contains the project's identity, structure, runtime behavior, common pitfalls, and verification procedures.
>
> If a fact in your training data conflicts with what is written here, this file wins for this project.

---

## 1. Project identity

**Name:** Content River (Qdrant Edition)
**Owner:** Dr. Saif (saif27217 on GitHub, drsaif.biochemistry@gmail.com)
**Domain:** Clinical biochemistry, sports medicine, molecular diagnostics
**Core function:** Daily automated research digest that **accumulates** into a personal Qdrant RAG corpus
**Primary deliverable:** Telegram brief at 12:00 PM IST every day

**What makes this project different from a "search → summarize" pipeline:**

1. It is **append-only** — papers are never deleted from `updates-v1`. After 30 days, you have a personal RAG knowledge base.
2. It is **deterministic** — the same calendar date always produces the same keyword rotation, the same DiceBear avatar seed, and the same book/advice/keyword set.
3. It is **zero-cost** — every external API is free, no auth, no rate limit issues for daily use.

---

## 2. Repository layout

Read this section before doing anything else. Every file in the repo has a specific role.

```
content-river-qdrant/
├── README.md                      # Human-readable overview, quick start
├── AGENTS.md                      # THIS FILE — agent skill document
├── .env.example                   # Secret template (QDRANT_URL, QDRANT_API_KEY, NOMIC_API_KEY)
├── requirements.txt               # Python dependencies
├── config/
│   └── content-river-config.json  # 24-keyword rotating pool — the main user-tunable file
├── scripts/
│   ├── content-river.py           # Main pipeline (241 lines, the executable brain)
│   └── content-river.sh           # Cron wrapper (calls python explicitly)
├── docs/
│   └── free-api-gems.md           # API reference: 6 verified free APIs, rate limits, etiquette
└── sample-output/
    └── sample-brief.md            # Example of what a daily Telegram brief looks like
```

### File-by-file purpose

| File | Read it when... | Modify it when... |
|---|---|---|
| `README.md` | You need a quick orientation | Never (regenerate from AGENTS.md if needed) |
| `AGENTS.md` | **First** — always | Adding new procedures, pitfalls, or sections |
| `.env.example` | Setting up secrets | Adding a new env var |
| `requirements.txt` | Installing dependencies | Adding a new Python dep |
| `config/content-river-config.json` | You want to know today's keywords | Adding/removing keywords, changing recency, changing collection |
| `scripts/content-river.py` | Debugging a run, extending logic | Adding a new API source, changing embed model, changing brief format |
| `scripts/content-river.sh` | Setting up cron | Changing python path or venv |
| `docs/free-api-gems.md` | Adding a new external API | Documenting a new verified API |
| `sample-output/sample-brief.md` | You want to see what the output looks like | Updating format examples |

---

## 3. Runtime architecture

The pipeline runs as a single Python process. Sequence:

```
1. Load config from config/content-river-config.json
2. Read env vars: QDRANT_URL, QDRANT_API_KEY, NOMIC_API_KEY
3. Calculate today's 3 keywords: rotation = (day_of_year * 3) % len(keywords)
4. Connect to Qdrant, scroll entire updates-v1 collection, build dedup set (DOIs)
5. For each of 3 keywords:
   a. GET https://api.openalex.org/works?search={kw}&sort=publication_date:desc&filter=from_publication_date:YYYY-MM-DD,type:article
   b. Reconstruct abstract from abstract_inverted_index (skip if <50 chars)
   c. Skip if DOI already in dedup set or already seen this run
   d. Build entry: {title, content, source=doi, tags=tag}
6. Write batch to /tmp/content-river-batch-YYYYMMDD.json
7. Call: rag-ingest-updates --file <batch>
   └─ This embeds with Nomic (768-dim) and upserts to Qdrant updates-v1
8. Fetch advice slip: GET https://api.adviceslip.com/advice
9. Fetch book: GET https://openlibrary.org/search.json?q=biochemistry (with User-Agent!)
10. Generate avatar:
    a. GET https://api.dicebear.com/7.x/lorelei/svg?seed=cr-YYYYMMDD → /tmp/avatar-...svg
    b. cairosvg.svg2png(...) → ~/.hermes/media_cache/avatar-...png
11. Print formatted brief to stdout (last line is MEDIA:filename.png for Telegram)
```

### Key functions in `content-river.py`

- `reconstruct_abstract(inverted_index)` — OpenAlex returns abstracts as `{word: [positions]}`; this rebuilds the original string.
- `fetch_openalex(query, rows, max_days)` — Returns list of dicts with doi, title, authors, year, abstract, journal, query. Skips papers with abstracts <50 chars.
- `fetch_openlibrary_book(query)` — Returns `{title, author, year, cover_id}` or None.
- `fetch_advice()` — Returns string advice or empty.
- `build_dedup_set()` — Scrolls Qdrant, returns set of lowercased DOIs.

---

## 4. Setup procedures

### 4.1 First-time setup (assumes fresh machine)

```bash
# Clone
git clone https://github.com/saif27217/content-river-qdrant.git
cd content-river-qdrant

# Python environment (use Hermes rag-env if available)
python3 -m venv ~/.hermes/rag-env
source ~/.hermes/rag-env/bin/activate
pip install -r requirements.txt

# Secrets — copy template, edit with real values
cp .env.example ~/.hermes/.env
nano ~/.hermes/.env
# Add: QDRANT_URL, QDRANT_API_KEY, NOMIC_API_KEY

# Qdrant collection (must exist before first run)
python3 -c "
from qdrant_client import QdrantClient
from qdrant_client.http import models
import os
with open(os.path.expanduser('~/.hermes/.env')) as f:
    env = dict(line.strip().split('=', 1) for line in f if '=' in line)
client = QdrantClient(url=env['QDRANT_URL'], api_key=env['QDRANT_API_KEY'])
client.create_collection(
    collection_name='updates-v1',
    vectors_config=models.VectorParams(size=768, distance=models.Distance.COSINE),
)
print('Collection ready')
"

# Make scripts executable
chmod +x scripts/content-river.sh scripts/content-river.py

# Test run
./scripts/content-river.sh
```

### 4.2 Adding the cron job

**System cron (recommended for production):**

```bash
# Edit crontab
crontab -e
# Add this line (06:30 UTC = 12:00 PM IST):
30 6 * * * /home/sak/.hermes/scripts/content-river.sh >> /var/log/content-river.log 2>&1
```

**Hermes cron:**

```bash
hermes cron add --name content-river \
  --schedule "30 6 * * *" \
  --command "/home/sak/.hermes/scripts/content-river.sh" \
  --deliver telegram
```

**Why the .sh wrapper exists:** System cron bypasses the `#!/home/sak/.hermes/rag-env/bin/python3` shebang. The wrapper calls python explicitly.

---

## 5. Common operations

### 5.1 Add or remove keywords

Edit `config/content-river-config.json`. Add/remove strings in the `keywords` array. The script auto-handles arbitrary list length via `(day_of_year * 3) % len(keywords)`. No code change needed.

### 5.2 Change the Qdrant collection

Edit `config/content-river-config.json` → change `target_collection`. The collection must already exist (see 4.1). Old collection is left untouched (append-only philosophy).

### 5.3 Change the avatar style

Edit `scripts/content-river.py` line ~196:

```python
avatar_url = f"https://api.dicebear.com/7.x/lorelei/svg?seed={avatar_seed}"
```

Replace `lorelei` with any DiceBear style: `avataaars`, `micah`, `bottts`, `fun-emoji`, `shapes`, `thumbs`, `pixel-art`, etc. See https://www.dicebear.com/styles for the full list.

### 5.4 Change the book query

Edit `scripts/content-river.py` line ~188:

```python
book = fetch_openlibrary_book("biochemistry")
```

Change `"biochemistry"` to any topic — `"clinical chemistry"`, `"endocrinology"`, `"sports nutrition"`, etc.

### 5.5 Add a new paper source

The current source is OpenAlex. To add Crossref as a backup:

1. Add a new function in `scripts/content-river.py`:

```python
def fetch_crossref(query, rows=5, max_days=90):
    cutoff = (today - timedelta(days=max_days)).strftime("%Y-%m-%d")
    params = {"query.bibliographic": query, "rows": rows, "from-pub-date": cutoff}
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ContentRiver/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        results = []
        for item in data.get("message", {}).get("items", []):
            abstract = (item.get("abstract") or "").strip()
            # Crossref rarely has abstracts — skip if missing
            if not abstract or len(abstract) < 50:
                continue
            doi = (item.get("DOI") or "").lower()
            results.append({
                "doi": doi, "title": item.get("title", ["?"])[0],
                "authors": (item.get("author") or [{}])[0].get("family", "?"),
                "year": item.get("issued", {}).get("date-parts", [[None]])[0][0],
                "abstract": abstract,
                "journal": (item.get("container-title") or [""])[0],
                "query": query,
            })
            if len(results) >= rows:
                break
        return results
    except Exception as e:
        print(f"Crossref error '{query}': {e}")
        return []
```

2. Call it after the OpenAlex loop in the main flow:

```python
for kw in today_keywords:
    papers = fetch_openalex(kw, rows=per_keyword, max_days=recency_days)
    papers += fetch_crossref(kw, rows=per_keyword, max_days=recency_days)  # <-- add
    time.sleep(0.3)
    # ... existing dedup logic
```

### 5.6 Query the RAG corpus

```python
from qdrant_client import QdrantClient
from nomic import embed

client = QdrantClient(url=..., api_key=...)
nomic.login("your_key")
vec = embed.text(["your search query"],
                 model="nomic-embed-text-v1.5",
                 task_type="search_query")["embeddings"][0]

results = client.search(
    collection_name="updates-v1",
    query_vector=vec,
    limit=5
)

for hit in results:
    print(f"[{hit.score:.2f}] {hit.payload['title']}")
    print(f"  DOI: {hit.payload['source']}")
    print(f"  {hit.payload['content'][:200]}...")
```

---

## 6. Verification procedures

Before declaring any change "done", run these checks.

### 6.1 Verify a single run succeeded

```bash
./scripts/content-river.sh 2>&1 | tee /tmp/cr-verify.log
```

Successful run indicators (all must be present):
- `Content River -- YYYY-MM-DD` header
- `Keywords: ...` line with 3 keywords
- `Existing entries: N` with N > 0 (after first run)
- `New papers WITH abstracts: N` with N >= 0
- For each ingested paper: `✅ Ingested: ...` line
- `MEDIA:avatar-cr-YYYYMMDD.png` as the last content line

### 6.2 Verify Qdrant has the new entries

```python
from qdrant_client import QdrantClient
client = QdrantClient(url=..., api_key=...)
count = client.count(collection_name="updates-v1").count
print(f"Total entries: {count}")
# Should grow by ~3 per day
```

### 6.3 Verify the cron is firing

```bash
# System cron
grep "content-river" /var/log/syslog  # Debian/Ubuntu
grep "content-river" /var/log/cron    # CentOS/RHEL

# Or check the script's own log
tail -50 /var/log/content-river.log
ls -lt ~/.hermes/media_cache/ | head -5
# Should see avatar-cr-YYYYMMDD.png with today's date
```

### 6.4 Verify RAG retrieval works

```python
# Should return the ingested papers with score > 0.5
results = client.search(collection_name="updates-v1", query_vector=vec, limit=3)
assert all(h.score > 0.5 for h in results)
```

---

## 7. Pitfalls and known issues

**This section is critical. If you are debugging a failure, check here first.**

### 7.1 Avatar `MEDIA:` directive not rendering in Telegram

**Symptom:** Script runs successfully, prints `MEDIA:avatar-cr-20260526.png`, but no photo appears in Telegram chat.

**Cause:** The Telegram gateway's MEDIA: parser sometimes fails on cron-generated output (whitespace, encoding, line ordering).

**Workaround:** The script still saves the PNG to `~/.hermes/media_cache/`. To re-send manually:
```bash
# Find today's avatar
ls -t ~/.hermes/media_cache/avatar-cr-*.png | head -1
# Then in Hermes: include MEDIA:/full/path/to/file.png in your response
```

**Permanent fix (in progress):** Convert from stdout-based delivery to explicit Telegram Bot API call from within the script.

### 7.2 Open Library returns 403

**Symptom:** `urllib.error.HTTPError: HTTP Error 403: Forbidden` from openlibrary.org.

**Cause:** Open Library blocks requests without a User-Agent header.

**Fix:** The script already sets `User-Agent: ContentRiver/1.0`. If you copy-paste code, preserve this header.

### 7.3 Cron job runs but script fails silently

**Symptom:** `media_cache/` has no new file for today's date, but cron log shows the wrapper ran.

**Cause:** Cron bypasses the shebang. If you put `#!...python` in the .py file and call it directly from cron, the system python (not rag-env python) runs, which lacks `qdrant-client`, `nomic`, `cairosvg`.

**Fix:** Always call the script via the .sh wrapper, which uses `exec` with the explicit python path.

### 7.4 "Collection not found" on first run

**Symptom:** `qdrant_client.http.exceptions.UnexpectedResponse: Collection not found`

**Cause:** `updates-v1` collection doesn't exist yet.

**Fix:** Run the collection creation snippet in section 4.1.

### 7.5 Nomic authentication failure

**Symptom:** `nomic.APIError: Unauthorized` or `nomic.AuthenticationError`

**Cause:** `NOMIC_API_KEY` is missing or expired.

**Fix:**
1. Get a free key at https://atlas.nomic.ai/
2. Add to `~/.hermes/.env`: `NOMIC_API_KEY=your_key`
3. The `rag-ingest-updates` script also checks `~/.nomic/credentials` as a fallback.

### 7.6 Papers with no abstract get silently skipped

**Symptom:** OpenAlex returns 5 papers, but only 2 get ingested.

**Cause:** The script filters out papers with abstracts <50 chars (line ~95 of content-river.py). This is intentional — papers without abstracts aren't useful for RAG.

**Fix:** Lower the threshold in `fetch_openalex` (line 95) to `len(abstract) < 20` if you want more papers at the cost of lower quality.

### 7.7 Same papers every day

**Symptom:** Daily brief shows the same papers repeatedly.

**Cause:** Rotation math is `(day_of_year * 3) % len(keywords)`. If you have exactly 24 keywords and don't change them, the rotation repeats every 80 days, but the **OpenAlex filter** `from_publication_date:YYYY-MM-DD` should still return fresh papers each day.

**If papers are truly identical:** Check that the system clock is correct and that `recency_days` in config is reasonable (90+).

### 7.8 OpenAlex rate limit

**Symptom:** `urllib.error.HTTPError: HTTP Error 429: Too Many Requests`

**Cause:** OpenAlex's anonymous pool is ~10 req/s. The script makes 3 requests per run (one per keyword), well under the limit. If you scale this up, add a `mailto` parameter:

```python
url = "https://api.openalex.org/works?mailto=drsaif.biochemistry@gmail.com&" + urllib.parse.urlencode(params)
```

This puts you in the "polite pool" with higher limits.

---

## 8. Extension recipes

### 8.1 Add a "trivia" section to the brief

```python
def fetch_trivia():
    try:
        req = urllib.request.Request("http://numbersapi.com/random/trivia?notfound=floor&min=1&max=100")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.read().decode("utf-8")
    except:
        return ""

# In main flow, after fetch_advice():
trivia = fetch_trivia()
if trivia:
    print(f"Trivia: {trivia}")
```

### 8.2 Send to multiple Telegram channels

The script writes to stdout. To fan out, modify the cron command:

```bash
# In crontab
30 6 * * * /home/sak/.hermes/scripts/content-river.sh 2>&1 | tee /var/log/cr.log | curl -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" -d "chat_id=CHANNEL_1&text=@/dev/stdin" && curl -X POST ...CHANNEL_2
```

### 8.3 Add Pexels images to briefs

Pexels requires an API key. Add to `.env`:

```
PEXELS_API_KEY=your_key
```

Then in the script:

```python
import os
def fetch_pexels_image(query):
    try:
        url = f"https://api.pexels.com/v1/search?query={query}&per_page=1"
        req = urllib.request.Request(url, headers={"Authorization": os.environ["PEXELS_API_KEY"]})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        if data.get("photos"):
            return data["photos"][0]["src"]["medium"]
    except:
        return ""
    return ""
```

### 8.4 Add a "weekly digest" mode

Create `scripts/content-river-weekly.py` that aggregates the last 7 days of `updates-v1` into a longer brief. Reuse `build_dedup_set()` pattern but query by `ingested_at > 7_days_ago` instead of by DOI.

---

## 9. Self-test commands

When you (the agent) need to confirm the project is healthy, run these:

```bash
# 1. Confirm files are present
ls -la scripts/ config/ docs/ sample-output/

# 2. Confirm config is valid JSON
python3 -c "import json; print(len(json.load(open('config/content-river-config.json'))['keywords']), 'keywords')"

# 3. Confirm python deps are installed
~/.hermes/rag-env/bin/python3 -c "import qdrant_client, nomic, cairosvg; print('All deps OK')"

# 4. Confirm env vars are set
~/.hermes/rag-env/bin/python3 -c "import os; from pathlib import Path; env = dict(line.strip().split('=', 1) for line in Path('~/.hermes/.env').expanduser().read_text().splitlines() if '=' in line); assert env.get('QDRANT_URL'); assert env.get('QDRANT_API_KEY'); print('Env OK')"

# 5. Confirm Qdrant collection exists
~/.hermes/rag-env/bin/python3 -c "
from qdrant_client import QdrantClient
import os
from pathlib import Path
env = dict(line.strip().split('=', 1) for line in Path('~/.hermes/.env').expanduser().read_text().splitlines() if '=' in line)
c = QdrantClient(url=env['QDRANT_URL'], api_key=env['QDRANT_API_KEY'])
print(f'updates-v1 has {c.count(\"updates-v1\").count} entries')
"

# 6. Confirm scripts are executable
test -x scripts/content-river.sh && echo "wrapper OK"
test -x scripts/content-river.py && echo "main OK"

# 7. Run a full dry-run
./scripts/content-river.sh 2>&1 | head -20
```

A healthy project passes all 7 checks.

---

## 10. Handoff notes

If you are a fresh agent with no prior context:

- **The user is Dr. Saif**, a clinical biochemistry professional in India (IST timezone).
- **The Telegram chat is the primary deliverable channel.** Avatar PNGs sometimes fail to render — don't panic if the user says "no avatar" after a cron run; the file is on disk.
- **The script is intentionally simple.** No LLM in the critical path — all output is templated. This is by design: cron should not depend on API cost or latency.
- **The Qdrant collection accumulates forever.** Never delete from `updates-v1`. If you need a fresh start, create `updates-v2` and update config.
- **The repo is public on GitHub.** Changes should be committed with descriptive messages and pushed to `main` (currently still `master` — please rebase or rename to `main` if you touch it).

---

## 11. Quick reference card

| Want to... | Do this |
|---|---|
| Add a keyword | Edit `config/content-river-config.json` |
| Change avatar style | Edit `scripts/content-river.py` line ~196 |
| Change book topic | Edit `scripts/content-river.py` line ~188 |
| Change Qdrant collection | Edit `config/content-river-config.json` `target_collection` |
| Run manually | `./scripts/content-river.sh` |
| Test deps | `~/.hermes/rag-env/bin/python3 -c "import qdrant_client, nomic, cairosvg"` |
| Check corpus size | `client.count("updates-v1").count` |
| Debug cron | `tail -50 /var/log/content-river.log` |
| Find today's avatar | `ls -t ~/.hermes/media_cache/avatar-cr-*.png \| head -1` |
| Reset everything | Create new collection, edit config, run manually |

---

**End of AGENTS.md. If you read this far, you have full operational context for content-river-qdrant.**
