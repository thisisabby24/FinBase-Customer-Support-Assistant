from pathlib import Path

import pymupdf

PDF_DIR = Path(__file__).resolve().parent / "data" / "pdfs"

CITATIONS = [
    ("sample_1.pdf", 1, "Section 1", ["1,000", "50,00,000", "8.00%", "7.50%"]),
    ("sample_1.pdf", 8, "Q001", ["8.00%", "senior"]),
    ("sample_1.pdf", 9, "Q009", ["50,00,000"]),
    ("sample_2.pdf", 9, "Q001", ["T+2"]),
    ("sample_2.pdf", 1, "Section 1", ["1,00,000", "5,000"]),
    ("sample_3.pdf", 2, "Section 1", ["1.50%", "Luxe"]),
    ("sample_3.pdf", 9, "Q001", ["1.50%"]),
    ("sample_4.pdf", 1, "Section 1", ["Zero", "balance"]),
    ("sample_4.pdf", 9, "Q001", ["minimum balance"]),
    ("sample_5.pdf", 3, "Section 6", ["3%", "1.5%", "6 months"]),
    ("sample_5.pdf", 9, "Q001", ["3%"]),
    ("sample_6.pdf", 2, "Section 2", ["Aadhaar", "PAN", "Passport"]),
    ("sample_6.pdf", 2, "Section 3", ["9:00 AM", "8:00 PM"]),
    ("sample_6.pdf", 3, "2,000", ["2,000"]),
]


def page_text(pdf, page):
    doc = pymupdf.open(PDF_DIR / pdf)
    text = doc[page - 1].get_text("text")
    doc.close()
    return text


for pdf, page, marker, facts in CITATIONS:
    text = page_text(pdf, page)
    compact = " ".join(text.split())
    print("=" * 80)
    print(pdf, "page", page, "marker", marker, "marker_found", marker.lower() in text.lower())
    for fact in facts:
        print("  fact", fact, fact.lower() in text.lower() or fact in text)
    print("  snippet:", compact[:280])

# Locate 2FA section heading
print("=" * 80)
print("sample_6 2FA headings")
doc = pymupdf.open(PDF_DIR / "sample_6.pdf")
for i, page in enumerate(doc, start=1):
    text = page.get_text("text")
    if "Two-Factor" in text or "2FA" in text or "2,000" in text:
        for line in text.splitlines():
            if line.strip().startswith("Section") or "Two-Factor" in line or "2FA" in line:
                print(f"  p{i}: {line.strip()[:160]}")
doc.close()

print("=" * 80)
print("sample_5 foreclosure headings")
doc = pymupdf.open(PDF_DIR / "sample_5.pdf")
for i, page in enumerate(doc, start=1):
    text = page.get_text("text")
    if "Foreclosure" in text or "foreclosure" in text:
        for line in text.splitlines():
            if line.strip().startswith("Section") or "3%" in line or "1.5%" in line:
                print(f"  p{i}: {line.strip()[:160]}")
doc.close()
