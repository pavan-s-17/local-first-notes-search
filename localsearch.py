import os
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

import argparse, hashlib, re, sqlite3, time
from collections import Counter
from pathlib import Path

import numpy as np
import pymupdf
from sentence_transformers import SentenceTransformer

# ---- settings (chosen from the experiments) ----
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MAX_DF = 0.08      # ignore keyword terms found in more than 8% of chunks
KW_WEIGHT = 0.5    # weight of the keyword list when fusing with semantic search
# ------------------------------------------------

DB = "index_" + MODEL.split("/")[-1] + ".db"
EXTS = {".txt", ".md", ".pdf"}

STOP = {"a", "an", "the", "is", "are", "was", "were", "do", "does", "did",
        "why", "what", "how", "when", "where", "which", "who", "of", "in",
        "on", "to", "for", "and", "or", "with", "by", "it", "its", "this",
        "that", "at", "as", "be", "from", "can", "i"}

# junk that OCR picked up from watermarks and scanner logos (specific to these notes)
JUNK_LINES = {"VTUADDA", "VTUADD", "VTUAD", "TUADDA", "JADDA", "ADDA", "DDA",
              "ODA", "VTI", "CamScanner", "CS", "cS", "cs", "2024-25"}
DATE_LINE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")

_model = None


def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL)
    return _model


def keyword_terms(query, con):
    words = [w.lower() for w in re.findall(r"\w+", query) if w.lower() not in STOP]
    if MAX_DF < 1.0:
        total = con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] or 1
        kept = []
        for w in words:
            row = con.execute("SELECT doc FROM fts_vocab WHERE term=?", (w,)).fetchone()
            if row and row[0] / total <= MAX_DF:
                kept.append(w)
        words = kept  # if every word is too common, the keyword list stays empty
    return " OR ".join(f'"{w}"' for w in words)


def connect():
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, hash TEXT);
    CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, path TEXT, text TEXT, emb BLOB);
    CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(text);
    CREATE VIRTUAL TABLE IF NOT EXISTS fts_vocab USING fts5vocab(fts, 'row');
    """)
    return con


def clean_text(raw: str) -> str:
    """Drop blank lines, watermark junk, dates, and long lines repeated on many pages."""
    lines = [ln.strip() for ln in raw.splitlines()]
    counts = Counter(ln for ln in lines if ln)
    keep = []
    for ln in lines:
        if not ln or ln in JUNK_LINES or DATE_LINE.match(ln):
            continue
        if len(ln) >= 12 and counts[ln] >= 5:  # repeated header/footer
            continue
        keep.append(ln)
    return "\n".join(keep)


def read_text(p: Path) -> str:
    if p.suffix.lower() == ".pdf":
        with pymupdf.open(p) as doc:
            raw = "\n".join(page.get_text() for page in doc)
    else:
        raw = p.read_text(encoding="utf-8", errors="ignore")
    return clean_text(raw)


def chunk(text, size=800, overlap=150):
    text = " ".join(text.split())
    step = size - overlap
    pieces = (text[i:i + size] for i in range(0, len(text), step))
    return [c for c in pieces if c.strip()]


def index(folder):
    model = get_model()
    con = connect()
    t0 = time.perf_counter()
    total_chunks = 0
    for p in sorted(Path(folder).rglob("*")):
        if p.suffix.lower() not in EXTS:
            continue
        # scanned PDFs are indexed through their OCR text file instead
        if p.suffix.lower() == ".pdf" and (p.parent / "ocr" / (p.stem + ".txt")).exists():
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        row = con.execute("SELECT hash FROM files WHERE path=?", (str(p),)).fetchone()
        if row and row[0] == h:
            continue  # unchanged
        try:
            pieces = chunk(read_text(p))
        except Exception as e:
            print("skip", p, e)
            continue
        if not pieces:
            print("WARNING: no text extracted (maybe scanned, run ocr_pdfs.py):", p)
            continue  # hash not saved, so it is retried next run
        words = " ".join(pieces).split()
        long_ratio = sum(len(w) > 25 for w in words) / max(len(words), 1)
        if long_ratio > 0.03:
            print(f"WARNING: text looks run-together ({long_ratio:.1%} very long words): {p}")

        old = [r[0] for r in con.execute("SELECT id FROM chunks WHERE path=?", (str(p),))]
        con.executemany("DELETE FROM fts WHERE rowid=?", [(i,) for i in old])
        con.execute("DELETE FROM chunks WHERE path=?", (str(p),))
        embs = model.encode(pieces, normalize_embeddings=True).astype(np.float32)
        for t, e in zip(pieces, embs):
            cur = con.execute(
                "INSERT INTO chunks(path,text,emb) VALUES(?,?,?)",
                (str(p), t, e.tobytes()))
            con.execute("INSERT INTO fts(rowid,text) VALUES(?,?)", (cur.lastrowid, t))
        con.execute("INSERT OR REPLACE INTO files VALUES(?,?)", (str(p), h))
        con.commit()
        total_chunks += len(pieces)
        print("indexed", p, f"({len(pieces)} chunks)")
    secs = time.perf_counter() - t0
    if total_chunks:
        print(f"done: {total_chunks} chunks in {secs:.1f}s ({total_chunks / secs * 60:.0f} chunks/min)")
    else:
        print("nothing new to index")


def retrieve(query, k=5, mode="hybrid", kw_weight=KW_WEIGHT):
    con = connect()
    rows = con.execute("SELECT id, path, text, emb FROM chunks").fetchall()
    if not rows:
        return []
    ranked = []  # list of (weight, {chunk_id: rank})

    if mode in ("hybrid", "semantic"):
        mat = np.vstack([np.frombuffer(r[3], dtype=np.float32) for r in rows])
        qv = get_model().encode([query], normalize_embeddings=True)[0]
        top = np.argsort(-(mat @ qv))[:50]
        ranked.append((1.0, {rows[i][0]: rank for rank, i in enumerate(top)}))

    if mode in ("hybrid", "keyword"):
        terms = keyword_terms(query, con)
        kw_rank = {}
        if terms:
            kw = con.execute(
                "SELECT rowid FROM fts WHERE fts MATCH ? ORDER BY rank LIMIT 50", (terms,)
            ).fetchall()
            kw_rank = {r[0]: i for i, r in enumerate(kw)}
        ranked.append((kw_weight if mode == "hybrid" else 1.0, kw_rank))

    scores = {}
    for weight, ranks in ranked:
        for cid, r in ranks.items():
            scores[cid] = scores.get(cid, 0) + weight / (60 + r)

    by_id = {r[0]: r for r in rows}
    best = sorted(scores, key=scores.get, reverse=True)[:k]
    return [(scores[c], by_id[c][1], by_id[c][2]) for c in best]


def search(query, k=5):
    results = retrieve(query, k)
    if not results:
        print("No results. If the index is empty, run: python localsearch.py index .\\docs")
        return
    for i, (score, path, text) in enumerate(results, 1):
        snippet = text if len(text) <= 300 else text[:300].rsplit(" ", 1)[0]
        print(f"\n{i}. {Path(path).name}  (score {score:.4f})\n   {snippet}...")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("index")
    a.add_argument("folder")
    b = sub.add_parser("search")
    b.add_argument("query")
    b.add_argument("-k", type=int, default=5)
    args = ap.parse_args()
    index(args.folder) if args.cmd == "index" else search(args.query, args.k)