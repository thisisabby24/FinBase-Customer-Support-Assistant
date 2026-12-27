from pathlib import Path
import pymupdf

PDF = Path(__file__).resolve().parent / "data" / "pdfs"

def dump(pdf, pages, needles):
    doc = pymupdf.open(PDF / pdf)
    print("=" * 80, pdf)
    for page_no in pages:
        text = doc[page_no - 1].get_text("text")
        print(f"--- page {page_no} ---")
        for line in text.splitlines():
            low = line.lower()
            if any(n.lower() in low for n in needles):
                print(line.strip()[:220])
    doc.close()

dump("sample_3.pdf", [1, 2, 9, 10], ["1.00%", "1.50%", "3.50%", "Metal", "Neo", "Luxe", "markup", "also applicable"])
dump("sample_5.pdf", [3, 9, 10], ["4.2", "6.2", "Section 6", "6 months", "foreclosure", "3%", "PL-02"])
dump("sample_2.pdf", [2, 8], ["T+1", "T+2", "T+5"])
dump("sample_6.pdf", [2, 3, 8, 9], ["Section 5", "Section 7", "Zero Liability", "2,000", "Two-Factor"])
