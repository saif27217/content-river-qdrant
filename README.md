# Content River — Qdrant Edition

> A daily automated biochemistry research digest that reads like a newsletter and accumulates a personal RAG corpus over time.

## What it does

Every day, Content River:

1. **Picks 3 rotating keywords** from a 24-keyword pool (clinical biochemistry, sports medicine, molecular diagnostics)
2. **Fetches fresh papers** from [OpenAlex](https://openalex.org/) — full abstracts, no API key
3. **Dedup-checks** against existing Qdrant entries by DOI
4. **Ingests** new papers into a Qdrant collection (`updates-v1`) — append-only RAG accumulator
5. **Composes** a daily Telegram brief with papers, a book (Open Library), an advice slip, and a deterministic avatar (DiceBear)

After 30 days, the `updates-v1` collection holds ~90 papers spanning clinical chemistry, sports medicine, and molecular diagnostics — queryable like any RAG knowledge base.

## Quick start

```bash
# 1. Clone
git clone https://github.com/saif27217/content-river-qdrant.git
cd content-river-qdrant

# 2. Install Python deps (Hermes rag-env recommended)
pip install -r requirements.txt

# 3. Configure secrets
cp .env.example .env
# Edit .env with your QDRANT_URL, QDRANT_API_KEY, NOMIC_API_KEY

# 4. Edit keyword pool
# config/content-river-config.json — add/remove freely

# 5. Run
./scripts/content-river.sh
```

## Architecture

```
┌─────────────┐    3 keywords/day     ┌──────────┐
│ 24-keyword  │ ────────────────────► │ OpenAlex │
│ config.json │                       │ (no key) │
└─────────────┘                       └─────┬────┘
                                            │ fresh papers
                                            ▼
                                   ┌────────────────┐
                                   │  Dedup check   │ ◄──┐
                                   │  (DOI lookup)  │    │
                                   └────────┬───────┘    │
                                            │ new only   │
                                            ▼            │
                                   ┌────────────────┐    │
                                   │  Qdrant upsert │────┘
                                   │  updates-v1    │ append-only
                                   │  (Nomic embeds)│
                                   └────────┬───────┘
                                            │
                                            ▼
                                   ┌────────────────┐
                                   │ Daily Brief    │
                                   │  → Telegram    │
                                   │  + Avatar PNG  │
                                   └────────────────┘
```

## Repository layout

```
content-river-qdrant/
├── README.md                      # This file
├── AGENTS.md                      # AI agent skill / source of truth
├── .env.example                   # Secret template
├── requirements.txt               # Python dependencies
├── config/
│   └── content-river-config.json  # 24-keyword rotating pool — edit me
├── scripts/
│   ├── content-river.py           # Main pipeline (241 lines)
│   └── content-river.sh           # Cron wrapper (bypasses shebang issue)
├── docs/
│   └── free-api-gems.md           # 6 verified free APIs with rate limits
└── sample-output/
    └── sample-brief.md            # Example daily brief
```

## Setup in detail

### Python environment

The original deployment uses a Hermes-managed virtual environment at `~/.hermes/rag-env/`. Standalone setup is identical:

```bash
python3 -m venv ~/.hermes/rag-env
source ~/.hermes/rag-env/bin/activate
pip install -r requirements.txt
```

Dependencies:
- `qdrant-client` — vector DB client
- `nomic` — embedding model (`nomic-embed-text-v1.5`)
- `cairosvg` — SVG → PNG conversion for Telegram avatars
- `urllib3` — HTTP requests (transitive)

### Environment variables

Place in `~/.hermes/.env` (or wherever your shell loads them):

```bash
QDRANT_URL=https://your-cluster.qdrant.io:6333
QDRANT_API_KEY=your_qdrant_api_key_here
NOMIC_API_KEY=your_nomic_api_key_here
```

The script reads these via `os.environ` at runtime.

### Qdrant collection

Create the target collection before first run. Nomic embeddings are 768-dimensional:

```python
from qdrant_client import QdrantClient
from qdrant_client.http import models
client = QdrantClient(url=..., api_key=...)
client.create_collection(
    collection_name="updates-v1",
    vectors_config=models.VectorParams(size=768, distance=models.Distance.COSINE),
)
```

### Telegram delivery

The script writes the daily brief to stdout. The accompanying `MEDIA:filename.png` line is parsed by the Telegram gateway and delivered as a native photo. If parsing fails, the PNG is still saved to `~/.hermes/media_cache/` for manual re-send.

## Configuration

Edit `config/content-river-config.json` to change behavior:

| Field | Purpose | Default |
|---|---|---|
| `keywords` | 24-keyword rotating pool | Clinical biochemistry focus |
| `papers_per_keyword` | Papers fetched per keyword per day | `3` |
| `recency_days` | OpenAlex publication date filter | `90` |
| `target_collection` | Qdrant destination | `updates-v1` |
| `tag` | Qdrant payload tag | `literature` |
| `telegram_brief` | Whether to format a Telegram brief | `true` |

The script rotates through `keywords` by `(day_of_year * 3) % len(keywords)`. Adding/removing keywords does not break rotation — the modulo handles arbitrary list length.

## Running manually

```bash
# Full daily run
./scripts/content-river.sh

# Verbose (capture stderr too)
./scripts/content-river.sh 2>&1 | tee /tmp/cr-debug.log
```

Successful run output:
```
Content River -- 2026-05-26
Keywords: liver function enzymes biomarkers, lipid metabolism cardiovascular, sports medicine exercise physiology

Existing entries: 17
New papers WITH abstracts: 3
✅ Ingested: Novel Biomarkers for HCC... [literature] → updates-v1 (a1b2c3d4...)
✅ Ingested: ApoB vs LDL-C Discordance... [literature] → updates-v1 (e5f6g7h8...)
✅ Ingested: Exercise-Induced Mitochondrial Biogenesis... [literature] → updates-v1 (i9j0k1l2...)

============================================================
Biochemistry Daily Brief -- May 26, 2026
============================================================
...
```

## Scheduling with cron

The cron environment bypasses shebangs. Use the explicit bash wrapper:

```bash
# System crontab
30 6 * * * /home/sak/.hermes/scripts/content-river.sh >> /var/log/content-river.log 2>&1

# Or Hermes cron
hermes cron add --name content-river \
  --schedule "30 6 * * *" \
  --command "/home/sak/.hermes/scripts/content-river.sh" \
  --deliver telegram
```

`30 6 * * *` = 06:30 UTC = 12:00 PM IST.

## Verified free APIs

All 6 APIs work without authentication. See [`docs/free-api-gems.md`](docs/free-api-gems.md) for full details.

| API | Purpose | Reliability |
|---|---|---|
| [OpenAlex](https://api.openalex.org/works) | Papers + abstracts | ✅ 100% |
| [Open Library](https://openlibrary.org/search.json) | Daily book pick | ✅ 100% |
| [Advice Slip](https://api.adviceslip.com/advice) | Inspirational tip | ✅ 100% |
| [DiceBear](https://api.dicebear.com/7.x/lorelei/svg) | Daily avatar | ✅ 100% |
| [Crossref](https://api.crossref.org/works) | Backup metadata | ✅ 100% |
| [Bored API](https://www.boredapi.com/api/activity) | Activity suggestion | ⚠️ intermittent |

## RAG integration

Query the accumulated corpus:

```python
from qdrant_client import QdrantClient
from nomic import embed

client = QdrantClient(url=..., api_key=...)
nomic.login("your_key")
vec = embed.text(["HbA1c 2024 ADA diagnostic threshold"],
                 model="nomic-embed-text-v1.5",
                 task_type="search_query")["embeddings"][0]

results = client.search(
    collection_name="updates-v1",
    query_vector=vec,
    limit=5
)

for hit in results:
    print(f"[{hit.score:.2f}] {hit.payload['title']}")
    print(f"  {hit.payload['content'][:200]}...")
```

## Known issues

- **Avatar `MEDIA:` directive** — Telegram's gateway sometimes fails to resolve `MEDIA:filename.png` in stdout. PNGs are still saved to `~/.hermes/media_cache/` so manual re-send works.
- **Open Library 403** — Always set `User-Agent` header, otherwise the request fails.
- **Cron shebang bypass** — System cron ignores `#!/path/to/python` — use the `.sh` wrapper.
- **Qdrant first run** — Collection must exist before first ingest or `rag-ingest-updates` fails.

## Documentation

- [AGENTS.md](AGENTS.md) — **AI agent skill file** — read this if you're an LLM agent
- [docs/free-api-gems.md](docs/free-api-gems.md) — API reference, rate limits, etiquette
- [sample-output/sample-brief.md](sample-output/sample-brief.md) — Example daily brief

## License

MIT — use freely, attribution appreciated.

---

Built for **Dr. Saif's** clinical biochemistry workflow. Fork, re-key, rebrand for any niche.
