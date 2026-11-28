import pymupdf
from pathlib import Path

for p in sorted(Path("docs").glob("*.pdf")):
    with pymupdf.open(p) as doc:
        chars = sum(len(page.get_text().strip()) for page in doc)
        images = sum(len(page.get_images()) for page in doc)
        print(f"{p.name:45s} pages={len(doc):3d} chars={chars:7d} images={images:4d}")