import hashlib
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
ORIG = ROOT / "reference-material" / "sample_datasets_ai_ml_assessments"
COPY = Path(__file__).resolve().parent / "data" / "pdfs"

NEEDLES = {
    "sample_1.pdf": ["1,000", "50,00,000", "8.00%", "7.50%", "1.00%", "cryptocurrency", "NOT"],
    "sample_2.pdf": ["1,00,000", "5,000", "T+2", "does not charge", "UPI"],
    "sample_3.pdf": ["1.0%", "1.50%", "1.00%", "5%", "250", "Neo", "Luxe", "Metal"],
    "sample_4.pdf": ["Zero", "zero", "3.50%", "6.00%", "IMPS", "NEFT", "199"],
    "sample_5.pdf": ["3%", "1.5%", "6 months", "720", "1.5%", "foreclosure"],
    "sample_6.pdf": ["9:00 AM", "8:00 PM", "Aadhaar", "PAN", "Passport", "Zero Liability", "2,000", "2FA"],
}


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


for name in [f"sample_{i}.pdf" for i in range(1, 7)]:
    orig = ORIG / name
    copy = COPY / name
    print("=" * 80)
    print(name, "orig_exists", orig.exists(), "copy_exists", copy.exists())
    if orig.exists() and copy.exists():
        print("hash_match", file_hash(orig) == file_hash(copy), "bytes", orig.stat().st_size)
    doc = pymupdf.open(copy)
    print("pages", doc.page_count)
    full = []
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        full.append(text)
        hits = [n for n in NEEDLES[name] if n.lower() in text.lower() or n in text]
        if hits:
            print(f"  page {i}: {hits}")
    joined = "\n".join(full)
    missing = [n for n in NEEDLES[name] if n.lower() not in joined.lower() and n not in joined]
    print("missing_needles", missing)
    # print first-page header snippet
    print("header:", " ".join(full[0].split())[:240])
    doc.close()
