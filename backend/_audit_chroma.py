from collections import Counter

import chromadb

client = chromadb.PersistentClient(path="./chroma_db")
print("collections", [c.name for c in client.list_collections()])
collection = client.get_collection("finbase_kb")
print("count", collection.count())
data = collection.get(include=["documents", "metadatas"])
pdfs = Counter()
missing_meta = 0
currency_i = 0
rupee = 0
pages_ok = 0
for text, meta in zip(data["documents"], data["metadatas"]):
    pdfs[meta.get("pdf")] += 1
    if not all(meta.get(k) not in (None, "") for k in ("pdf", "page", "section", "category", "doc_code", "title")):
        missing_meta += 1
    if isinstance(meta.get("page"), int) and meta["page"] >= 1:
        pages_ok += 1
    if "I1,000" in text or "I5,000" in text or "I2,000" in text:
        currency_i += 1
    if "₹" in text:
        rupee += 1

print("pdf_counts", dict(pdfs))
print("missing_meta", missing_meta, "pages_ok", pages_ok, "chunks_with_rupee", rupee, "chunks_with_I_amount", currency_i)

# duplicate ids?
ids = data["ids"]
print("unique_ids", len(set(ids)), "total_ids", len(ids))

# sample metadata
for meta in data["metadatas"][:3]:
    print("sample_meta", meta)

# check a few known facts exist in stored chunks
needles = {
    "sample_1.pdf": ["₹1,000", "8.00%", "50,00,000"],
    "sample_2.pdf": ["₹1,00,000", "T+2", "₹5,000"],
    "sample_3.pdf": ["1.50%", "1.00%", "1.0%"],
    "sample_4.pdf": ["3.50%", "6.00%", "₹199"],
    "sample_5.pdf": ["720", "3%", "1.5%"],
    "sample_6.pdf": ["9:00 AM", "Aadhaar", "₹2,000"],
}
for pdf, facts in needles.items():
    blob = "\n".join(text for text, meta in zip(data["documents"], data["metadatas"]) if meta.get("pdf") == pdf)
    print(pdf, {fact: fact in blob for fact in facts})
