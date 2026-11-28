import numpy as np
import pymupdf
from pathlib import Path

try:
    from rapidocr import RapidOCR
    NEW_API = True
except ImportError:
    from rapidocr_onnxruntime import RapidOCR
    NEW_API = False

engine = RapidOCR()

# duplicate copy of Module-4; skipping avoids near-identical chunks crowding results
SKIP = {"04_BCS402-Module-4 (1).pdf"}


def ocr_image(img):
    if NEW_API:
        res = engine(img)
        return "\n".join(res.txts) if res.txts else ""
    res, _ = engine(img)
    return "\n".join(r[1] for r in res) if res else ""


out_dir = Path("docs/ocr")
out_dir.mkdir(parents=True, exist_ok=True)

for p in sorted(Path("docs").glob("*.pdf")):
    out = out_dir / (p.stem + ".txt")
    if p.name in SKIP or out.exists():
        continue
    with pymupdf.open(p) as doc:
        if sum(len(pg.get_text().strip()) for pg in doc) > 0:
            continue  # already has a text layer
        pages = []
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=150, alpha=False)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width, pix.n).copy()
            pages.append(ocr_image(img))
            print(f"{p.name}: page {i + 1}/{len(doc)}", end="\r")
    out.write_text("\n\n".join(pages), encoding="utf-8")
    print(f"\nwrote {out} ({sum(len(t) for t in pages)} chars)")