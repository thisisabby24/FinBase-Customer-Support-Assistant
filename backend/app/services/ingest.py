from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pymupdf

from app.core.config import get_settings
from app.services.embeddings import embed_texts
from app.services.vector_store import collection_is_compatible, get_collection, reset_collection

DOCUMENTS = {
    "sample_1.pdf": {
        "title": "FinBase Fixed Deposits & Wealth Products Master Guidelines",
        "category": "fixed_deposits_wealth",
        "doc_code": "FB-POL-FDW-2026-V3",
    },
    "sample_2.pdf": {
        "title": "FinBase Payments, UPI & Refund Settlement SOP",
        "category": "payments_upi",
        "doc_code": "FB-SOP-PAY-2026-V4",
    },
    "sample_3.pdf": {
        "title": "FinBase Credit Cards Comprehensive Handbook & Cardholder Agreement",
        "category": "credit_cards",
        "doc_code": "FB-POL-CC-2026-V5",
    },
    "sample_4.pdf": {
        "title": "FinBase Digital Savings Accounts & Banking Operations Manual",
        "category": "savings_banking",
        "doc_code": "FB-POL-SAV-2026-V3",
    },
    "sample_5.pdf": {
        "title": "FinBase Personal Loans Master Policy & Operational Manual",
        "category": "personal_loans",
        "doc_code": "FB-POL-PL-2026-V4",
    },
    "sample_6.pdf": {
        "title": "FinBase KYC Verification, Compliance & Security Master Document",
        "category": "kyc_security",
        "doc_code": "FB-POL-KYC-SEC-2026-V5",
    },
}

SECTION_RE = re.compile(
    r"^(Section\s+(?:\d+|[A-Z]+-EXT-\d+)\s*:\s*.+)$",
    re.IGNORECASE | re.MULTILINE,
)
FAQ_RE = re.compile(r"^(Q\d{3}:\s*.+)$", re.MULTILINE)
CURRENCY_RE = re.compile(r"(?<![A-Za-z])I(?=\d)")
WHITESPACE_RE = re.compile(r"[ \t]+")
MULTI_NL_RE = re.compile(r"\n{3,}")


def restore_currency(text: str) -> str:
    """PDF extraction maps the missing rupee glyph to 'I' before amounts."""
    return CURRENCY_RE.sub("₹", text)


def clean_text(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\uf0b7", "•")
    text = restore_currency(text)
    text = WHITESPACE_RE.sub(" ", text)
    text = MULTI_NL_RE.sub("\n\n", text)
    return text.strip()


def fingerprint(text: str) -> str:
    faq_match = re.search(r"Q\d{3}:\s*(.+)", text)
    if faq_match:
        question = re.sub(r"\([^)]*\)", "", faq_match.group(1))
        question = re.sub(r"\s+", " ", question).strip().lower()
        return hashlib.sha1(f"faq:{question}".encode("utf-8")).hexdigest()
    normalized = text.lower()
    normalized = re.sub(r"section\s+\d+", "section n", normalized)
    normalized = re.sub(r"\d+", "0", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


def split_sections(page_text: str, current_section: str) -> tuple[list[tuple[str, str]], str]:
    matches = list(SECTION_RE.finditer(page_text))
    if not matches:
        return [(current_section, page_text)], current_section

    blocks: list[tuple[str, str]] = []
    if matches[0].start() > 0:
        preamble = page_text[: matches[0].start()].strip()
        if preamble:
            blocks.append((current_section, preamble))

    for index, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(page_text)
        body = page_text[start:end].strip()
        blocks.append((heading, f"{heading}\n{body}".strip()))
        current_section = heading
    return blocks, current_section


def split_faq_items(section: str, text: str) -> list[tuple[str, str]]:
    if "FAQ" not in section.upper() and not FAQ_RE.search(text):
        return [(section, text)]
    matches = list(FAQ_RE.finditer(text))
    if not matches:
        return [(section, text)]

    items: list[tuple[str, str]] = []
    if matches[0].start() > 0:
        preamble = text[: matches[0].start()].strip()
        if preamble:
            items.append((section, preamble))
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        item = text[start:end].strip()
        heading = match.group(1).strip()
        items.append((f"{section} | {heading}", item))
    return items


def chunk_long_text(text: str, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            split_at = text.rfind("\n", start + max_chars // 2, end)
            if split_at == -1:
                split_at = text.rfind(" ", start + max_chars // 2, end)
            if split_at != -1:
                end = split_at
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def extract_pdf_chunks(pdf_path: Path) -> list[dict]:
    meta = DOCUMENTS[pdf_path.name]
    doc = pymupdf.open(pdf_path)
    current_section = "Document Header"
    seen: set[str] = set()
    records: list[dict] = []

    for page_index, page in enumerate(doc, start=1):
        page_text = clean_text(page.get_text("text"))
        if not page_text:
            continue
        blocks, current_section = split_sections(page_text, current_section)
        for section, block in blocks:
            for item_section, item_text in split_faq_items(section, block):
                for piece in chunk_long_text(item_text):
                    key = fingerprint(piece)
                    if key in seen:
                        continue
                    seen.add(key)
                    chunk_id = hashlib.sha1(
                        f"{pdf_path.name}|{page_index}|{item_section}|{piece[:80]}".encode("utf-8")
                    ).hexdigest()[:16]
                    records.append(
                        {
                            "id": f"{pdf_path.stem}-{chunk_id}",
                            "text": piece,
                            "metadata": {
                                "pdf": pdf_path.name,
                                "title": meta["title"],
                                "page": page_index,
                                "section": item_section[:300],
                                "category": meta["category"],
                                "doc_code": meta["doc_code"],
                            },
                        }
                    )
    doc.close()
    return records


def ingest_all(force: bool = False) -> dict:
    settings = get_settings()
    pdf_dir = settings.pdf_directory
    collection = get_collection()
    existing = collection.count()
    if existing > 0 and not force and collection_is_compatible(collection):
        pdfs = sorted({m.get("pdf") for m in collection.get(include=["metadatas"])["metadatas"]})
        return {"status": "already_indexed", "chunks": existing, "pdfs": pdfs}

    reset_collection()
    collection = get_collection()
    all_records: list[dict] = []
    missing = [name for name in DOCUMENTS if not (pdf_dir / name).exists()]
    if missing:
        raise FileNotFoundError(f"Missing PDFs: {', '.join(missing)}")

    for name in DOCUMENTS:
        all_records.extend(extract_pdf_chunks(pdf_dir / name))

    if not all_records:
        raise RuntimeError("No chunks extracted from the supplied PDFs.")

    embeddings = embed_texts([record["text"] for record in all_records])
    collection.add(
        ids=[record["id"] for record in all_records],
        documents=[record["text"] for record in all_records],
        metadatas=[record["metadata"] for record in all_records],
        embeddings=embeddings,
    )
    pdfs = sorted({record["metadata"]["pdf"] for record in all_records})
    return {"status": "indexed", "chunks": len(all_records), "pdfs": pdfs}


if __name__ == "__main__":
    result = ingest_all(force=True)
    print(result)
