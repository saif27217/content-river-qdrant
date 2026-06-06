#!/home/sak/.hermes/rag-env/bin/python3
"""
Content River v2 — Daily Biochemistry Research Digest + RAG Accumulator
Picks 3 rotating keywords -> OpenAlex (has abstracts!) -> dedup check -> Qdrant upsert -> Telegram brief.
Config: ~/.hermes/scripts/content-river-config.json (edit keywords there)
"""

import json, os, sys, math, re
from datetime import datetime, timezone, timedelta

# Paths
CONFIG_PATH = os.path.expanduser("~/.hermes/scripts/content-river-config.json")
INGEST_CMD  = os.path.expanduser("~/.hermes/bin/rag-ingest-updates")
BATCH_PATH  = os.path.expanduser(f"/tmp/content-river-batch-{datetime.now().strftime('%Y%m%d')}.json")

# Load Config
with open(CONFIG_PATH) as f:
    cfg = json.load(f)

keywords       = cfg["keywords"]
per_keyword    = cfg["papers_per_keyword"]
recency_days   = cfg["recency_days"]
target_col     = cfg["target_collection"]
tag            = cfg["tag"]

# Rotate keywords
today = datetime.now(timezone.utc)
day_of_year = today.timetuple().tm_yday
start_idx = (day_of_year * 3) % len(keywords)
today_keywords = [keywords[(start_idx + i) % len(keywords)] for i in range(3)]

print(f"Content River -- {today.strftime('%Y-%m-%d')}")
print(f"Keywords: {', '.join(today_keywords)}")
print()

# Qdrant helpers -- reads env vars (already loaded by rag-env)
def resolve_qdrant_creds():
    qurl = os.environ.get("QDRANT_URL", "")
    qkey = os.environ.get("QDRANT_API_KEY", "")
    return qurl, qkey

def build_dedup_set():
    from qdrant_client import QdrantClient
    url, key = resolve_qdrant_creds()
    client = QdrantClient(url=url, api_key=key)
    existing = set()
    next_offset = None
    while True:
        result = client.scroll(
            collection_name=target_col, limit=1000,
            offset=next_offset, with_payload=["source"], with_vectors=False,
        )
        points, next_offset = result
        for p in points:
            src = p.payload.get("source", "")
            if src:
                existing.add(src.strip().lower())
        if next_offset is None or next_offset == "":
            break
    print(f"Existing entries: {len(existing)}")
    return existing

dedup = build_dedup_set()

# OpenAlex fetcher
import urllib.request, urllib.parse, time

def reconstruct_abstract(inverted_index):
    if not inverted_index:
        return ""
    word_list = []
    for word, positions in inverted_index.items():
        for pos in positions:
            word_list.append((pos, word))
    word_list.sort()
    return " ".join(w for _, w in word_list)

def fetch_openalex(query, rows=5, max_days=90):
    cutoff = (today - timedelta(days=max_days)).strftime("%Y-%m-%d")
    params = {
        "search": query,
        "sort": "publication_date:desc",
        "per_page": rows * 2,
        "filter": f"from_publication_date:{cutoff},type:article",
    }
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ContentRiver/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        results = []
        for item in data.get("results", []):
            abstract_raw = item.get("abstract_inverted_index")
            abstract = reconstruct_abstract(abstract_raw).strip()
            if not abstract or len(abstract) < 50:
                continue
            doi_raw = item.get("doi", "") or ""
            doi = doi_raw.replace("https://doi.org/", "")
            title = item.get("title", "?")
            authors = item.get("authorships", [])
            author_str = authors[0].get("author", {}).get("display_name", "?") if authors else "?"
            pub_date = item.get("publication_date", "")
            year = pub_date[:4] if len(pub_date) >= 4 else "?"
            source = item.get("primary_location", {}).get("source", {}) or {}
            journal = source.get("display_name", "")
            results.append({
                "doi": doi, "title": title,
                "authors": author_str, "year": year,
                "abstract": abstract, "journal": journal,
                "query": query,
            })
            if len(results) >= rows:
                break
        return results
    except Exception as e:
        print(f"OpenAlex error '{query}': {e}")
        return []

def fetch_openlibrary_book(query):
    params = {"q": query, "limit": 1}
    url = "https://openlibrary.org/search.json?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ContentRiver/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        docs = data.get("docs", [])
        if docs:
            d = docs[0]
            return {"title": d.get("title", "?"), "author": (d.get("author_name") or ["?"])[0], "year": d.get("first_publish_year", "?"), "cover_id": d.get("cover_i")}
    except:
        pass
    return None

def fetch_advice():
    try:
        req = urllib.request.Request("https://api.adviceslip.com/advice")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
        return data.get("slip", {}).get("advice", "")
    except:
        return ""

# Fetch papers for all 3 keywords
all_new = []
seen_dois = set()

for kw in today_keywords:
    papers = fetch_openalex(kw, rows=per_keyword, max_days=recency_days)
    time.sleep(0.3)
    for p in papers:
        doi_key = (p["doi"] or "").strip().lower()
        if doi_key and doi_key in dedup:
            continue
        if doi_key and doi_key in seen_dois:
            continue
        seen_dois.add(doi_key)
        all_new.append(p)

print(f"New papers WITH abstracts: {len(all_new)}")
print()

# Build batch -> Qdrant
batch_entries = []
for p in all_new:
    content = f"Title: {p['title']}\nAuthors: {p['authors']} ({p['year']})\nJournal: {p['journal']}\nDOI: {p['doi']}\n\n{p['abstract']}"
    entry = {"title": p["title"][:200], "content": content[:5000], "source": p["doi"], "tags": tag}
    batch_entries.append(entry)

ingested_count = 0
if batch_entries:
    with open(BATCH_PATH, "w") as f:
        json.dump(batch_entries, f, indent=2)
    import subprocess
    result = subprocess.run([INGEST_CMD, "--file", BATCH_PATH], capture_output=True, text=True, timeout=120)
    for line in result.stdout.strip().split("\n"):
        if "Ingested" in line:
            print(line)
    if result.stderr:
        err = result.stderr[:300]
        if "AttributeError" not in err:
            print("STDERR:", err)
    ingested_count = len(batch_entries)
else:
    print("No new papers today.")

# Telegram brief
advice = fetch_advice()
book = fetch_openlibrary_book("biochemistry")
avatar_seed = f"cr-{today.strftime('%Y%m%d')}"
avatar_png_name = f"avatar-{avatar_seed}.png"
avatar_svg_path = f"/tmp/avatar-{avatar_seed}.svg"
avatar_png_path = os.path.expanduser(f"~/.hermes/media_cache/{avatar_png_name}")

# Download and convert avatar to PNG for Telegram
import urllib.request
avatar_url = f"https://api.dicebear.com/7.x/lorelei/svg?seed={avatar_seed}"
try:
    urllib.request.urlretrieve(avatar_url, avatar_svg_path)
    import cairosvg
    cairosvg.svg2png(url=avatar_svg_path, write_to=avatar_png_path, output_width=512, output_height=512)
except Exception as e:
    print(f"  [Avatar conversion error: {e}]")
    avatar_png_path = None

print()
print("=" * 60)
print(f"Biochemistry Daily Brief -- {today.strftime('%B %d, %Y')}")
print("=" * 60)
print()
print(f"Keywords: {', '.join(today_keywords)}")
print()
print(f"RAG Corpus: {len(dedup) + ingested_count} papers total (+{ingested_count} new)")
print()

if all_new:
    print("New Papers:")
    for i, p in enumerate(all_new[:5], 1):
        preview = p['abstract'][:400].replace('\n', ' ')
        jstr = f" [{p['journal']}]" if p['journal'] else ""
        print(f"  {i}. {p['title']}")
        print(f"     {p['authors']} ({p['year']}){jstr}")
        print(f"     {preview}...")
        print()

if book:
    cover = ""
    if book.get("cover_id"):
        cover = f"\n     ![](https://covers.openlibrary.org/b/id/{book['cover_id']}-M.jpg)"
    print(f"Book: {book['title']} -- {book['author']} ({book['year']}){cover}")
    print()

if advice:
    print(f"Advice: \"{advice}\"")
    print()

# Output avatar as MEDIA for Telegram
if avatar_png_path and os.path.exists(avatar_png_path):
    print(f"MEDIA:{avatar_png_name}")
else:
    print(f"![](https://api.dicebear.com/7.x/lorelei/svg?seed={avatar_seed})")
print(f"---\n_Next: {(today + timedelta(days=1)).strftime('%Y-%m-%d')}_")
