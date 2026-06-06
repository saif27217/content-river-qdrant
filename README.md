# Content River — Qdrant Edition

A daily automated biochemistry research digest that:

1. **Picks 3 rotating keywords** from a 24-keyword pool
2. **Fetches fresh papers** from [OpenAlex](https://openalex.org/) (real abstracts, no auth)
3. **Dedup-checks** against existing Qdrant entries (by DOI)
4. **Ingests** new papers into a Qdrant collection (`updates-v1`) — append-only RAG accumulator
5. **Composes** a daily Telegram brief with papers, a book (Open Library), an advice slip, and a deterministic avatar (DiceBear)

Designed for **Dr. Saif's** clinical biochemistry / sports medicine niche, but easily generalizable to any keyword pool.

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

## Setup

### 1. Python environment (Hermes `rag-env` is recommended)

```bash
python3 -m venv ~/.hermes/rag-env
source ~/.hermes/rag-env/bin/activate
pip install qdrant-client nomic urllib3 cairosvg
```

### 2. Configure `~/.hermes/.env`

```bash
QDRANT_URL=https://your-cluster.qdrant.io:6333
QDRANT_API_KEY=your_qdrant_key
NOMIC_API_KEY=your_nomic_key
```

### 3. Edit `config/content-river-config.json`

Add/remove keywords freely. The script rotates through them daily and picks 3.

```json
{
  "keywords": ["biochemistry clinical diagnostics", "lipid metabolism cardiovascular", ...],
  "papers_per_keyword": 3,
  "recency_days": 90,
  "target_collection": "updates-v1",
  "tag": "literature"
}
```

### 4. Install cron wrapper

```bash
chmod +x scripts/content-river.sh scripts/content-river.py
cp scripts/content-river.sh /home/sak/.hermes/scripts/
```

### 5. Schedule via Hermes cron (or system cron)

```bash
# Hermes cron at 06:30 UTC = 12:00 PM IST daily
hermes cron add --name content-river \
  --schedule "30 6 * * *" \
  --command "/home/sak/.hermes/scripts/content-river.sh" \
  --deliver telegram
```

## Running manually

```bash
# Full daily run
./scripts/content-river.sh

# Verbose output (stdout)
./scripts/content-river.sh 2>&1 | tee /tmp/cr-debug.log
```

## Verified Free APIs (zero auth, all live)

| API | Purpose | Reliability |
|---|---|---|
| [OpenAlex](https://api.openalex.org/works) | Papers + abstracts | ✅ 100% |
| [Open Library](https://openlibrary.org/search.json) | Daily book pick | ✅ 100% |
| [Advice Slip](https://api.adviceslip.com/advice) | Inspirational tip | ✅ 100% |
| [DiceBear](https://api.dicebear.com/7.x/lorelei/svg) | Daily avatar | ✅ 100% |
| [Crossref](https://api.crossref.org/works) | Backup metadata | ✅ 100% |
| [Bored API](https://www.boredapi.com/api/activity) | Activity suggestion | ⚠️ intermittent |
| [FakerAPI](https://fakerapi.it/en) | Synthetic test data | ✅ 100% |

See [`docs/free-api-gems.md`](docs/free-api-gems.md) for details.

## RAG Integration

Each daily run **accumulates** papers into `updates-v1`. After 30 days, the collection has ~90 papers spanning clinical chemistry, sports medicine, and molecular diagnostics.

Query via [soffos-rag](https://github.com) skill or directly:

```python
from qdrant_client import QdrantClient
client = QdrantClient(url=..., api_key=...)
results = client.search(
    collection_name="updates-v1",
    query_vector=embed("HbA1c 2024 ADA diagnostic threshold"),
    limit=5
)
```

## Cron debugging

Cron bypasses shebangs — use the explicit `content-river.sh` wrapper:

```bash
cat scripts/content-river.sh
#!/usr/bin/env bash
exec /home/sak/.hermes/rag-env/bin/python3 /home/sak/.hermes/scripts/content-river.py
```

## Known issue: avatar MEDIA: directive

`MEDIA:filename.png` in script stdout sometimes fails to render in Telegram. Workaround: script saves PNGs to `~/.hermes/media_cache/` so they're always available for manual re-send.

## Files

```
content-river-qdrant/
├── README.md
├── config/
│   └── content-river-config.json     # 24-keyword rotating pool (edit me)
├── scripts/
│   ├── content-river.py              # Main pipeline (241 lines)
│   └── content-river.sh              # Cron wrapper
├── docs/
│   ├── free-api-gems.md              # 6 verified free APIs
│   └── architecture.md               # Data flow diagram
└── sample-output/
    └── sample-brief.md               # Example daily brief
```

## License

MIT — use freely, attribution appreciated.
