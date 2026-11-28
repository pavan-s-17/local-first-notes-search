# Local-First Notes Search

Search and question answering over my own study notes (text PDFs and scanned lecture slides). Embeddings, keyword search, OCR and the answer model all run on my laptop.

## What it does

- Indexes PDF, Markdown and text files. Scanned PDFs are OCR'd first (RapidOCR).
- Hybrid retrieval: semantic embeddings (all-MiniLM-L6-v2) plus SQLite FTS5 keyword search, merged with reciprocal rank fusion.
- Optional answers with numbered citations from a local LLM through Ollama, limited to one subject with `--in`.

## Architecture

```
PDF / MD / TXT -> text extraction (PyMuPDF; scanned PDFs via RapidOCR)
               -> cleaning (repeated headers/footers, watermarks)
               -> 800-char chunks, 150 overlap
                    |-> embeddings (MiniLM) ----------\
                    |-> SQLite FTS5 keyword index ----- rank fusion -> top-k chunks
query -> embedding + keyword terms (very common words dropped) -/            |
                                                                  Ollama prompt with numbered excerpts
                                                                  -> answer + cited sources
```

## Setup (Windows PowerShell, Python 3.11)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Put notes in `docs\`. For scanned PDFs run `python ocr_pdfs.py` once; it writes text files to `docs\ocr\`.

The test queries in `eval.py` refer to my private course notes, which are not in this repository, so `eval.py` will not run without them. To reproduce the method, put your own notes in `docs\` and replace the `TESTS` list with your own queries in the same format.

## Usage

```powershell
python localsearch.py index .\docs
python localsearch.py search "how does paging work"
python ask.py "what is a dirty bit" --in os      # needs Ollama running
python eval.py                                   # retrieval metrics
python bench.py                                  # timing
```

`--in` takes `os`, `toc`, `micro`, or any text from a file name. The first run downloads the embedding model from Hugging Face (RapidOCR may also download its models the first time you run `ocr_pdfs.py`). After that, run `$env:HF_HUB_OFFLINE = "1"` in PowerShell to block Hugging Face network calls; search and answers still work from the local cache (tested). Ollama runs on localhost.

## Results

59 test queries (20 exact-term, 39 vague/paraphrased). A hit means a chunk from the right file containing a required phrase is in the top 5.

| Method | recall@1 | recall@5 | MRR |
|---|---|---|---|
| Semantic only | 0.64 | 0.86 | 0.73 |
| Keyword only | 0.59 | 0.80 | 0.67 |
| Hybrid (keyword weight 0.5) | 0.71 | 0.92 | 0.79 |

By query type, recall@1 / recall@5:

| Method | Exact-term (20) | Vague (39) |
|---|---|---|
| Semantic | 0.70 / 0.90 | 0.62 / 0.85 |
| Keyword | 0.90 / 1.00 | 0.44 / 0.69 |
| Hybrid | 0.85 / 1.00 | 0.64 / 0.87 |

Keyword search is best on exact terms and weakest on paraphrased questions. Semantic search is the reverse. Hybrid is close to the better of the two on each type.

Other experiments:
- Ignoring keyword terms that appear in more than 8% of chunks (`MAX_DF`) kept recall@5 the same and made results more stable across fusion weights.
- `multi-qa-MiniLM-L6-cos-v1` scored about 4 points lower recall@5 than `all-MiniLM-L6-v2` on these queries, so I kept the latter.

**Caveat:** the test queries were written with an AI assistant using the notes as the source, and I chose the settings after seeing the results on the same queries. Treat the numbers as optimistic. A held-out set of my own queries is still to do.

## Performance (CPU-only laptop, 15.7 GiB RAM)

- 9 files, 594 chunks, indexed in 35 s (about 1,000 chunks/min, model load excluded). Database: 3.5 MB.
- Hybrid query: median 40 ms, p95 52 ms.
- Answer generation (Ollama, llama3 8B): about 50-80 s per answer on CPU. This dominates end-to-end time.

## Known limitations

- 5 of 59 queries are missed by hybrid search. Most share no words with the notes (for example "states that no input string can tell apart" for "distinguishable"), so neither method can match them.
- A term that appears in two subjects (for example "thrashing", "dirty bit") can pull in the wrong subject. `--in` fixes this by hand; there is no automatic detection.
- OCR garbles diagrams and tables, so questions about figures retrieve poorly.
- Two lecturers' notes cover some topics, so top results often show both versions.
- Similarity search is brute force over all vectors. Fine at 594 chunks; a larger corpus would need an approximate index.
- Small local models sometimes ignore the citation format; the sources list shows only chunks the model actually cited.

## Design decisions

- **SQLite for everything:** one file, no server, FTS5 built in.
- **Rank fusion instead of score mixing:** BM25 and cosine scores are not comparable, ranks are.
- **Dropping very common terms:** words like "memory" and "system" appear in most chunks of an OS or architecture textbook and add noise to keyword ranking.
- **Refuse instead of guess:** the prompt tells the model to say it can't find the answer when the excerpts do not cover the question.
- **Incremental indexing:** unchanged files are skipped by SHA-256 hash.

## Contact

Pavan S, CSE student. Email: pavan57418@gmail.com. LinkedIn: https://www.linkedin.com/in/pavan-s-0025b1334/.   