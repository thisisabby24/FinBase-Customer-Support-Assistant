from pathlib import Path
import pymupdf

def search(pdf, needles):
    doc = pymupdf.open(Path("data/pdfs") / pdf)
    print("=" * 80, pdf)
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        for line in text.splitlines():
            if any(n.lower() in line.lower() for n in needles):
                print(f"p{i}: {line.strip()[:200]}")
    doc.close()

search("sample_2.pdf", ["does not charge", "PAY-REC-0009", "48 business", "UTR", "zero fee", "no fee"])
search("sample_4.pdf", ["199", "anniversary", "issuance", "physical debit"])
search("sample_3.pdf", ["30 days", "SMS", "Tier Scope", "Neo, Luxe, and Metal"])
