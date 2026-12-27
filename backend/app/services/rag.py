from __future__ import annotations

import re
import uuid
from collections import defaultdict

from app.core.config import get_settings
from app.services.embeddings import embed_query
from app.services.llm import LLMError, generate_answer
from app.services.vector_store import get_collection

CONVERSATIONS: dict[str, list[dict]] = defaultdict(list)
FOLLOWUP_RE = re.compile(
    r"^(what about|how about|and |also |same for|for senior|what if)\b",
    re.IGNORECASE,
)
NOT_FOUND_MESSAGE = (
    "I couldn't find this information in the FinBase knowledge base. "
    "Please contact FinBase customer support for clarification."
)

SYSTEM_PROMPT = """You are FinBase's customer support assistant.

Answer the customer's question using only the provided financial knowledge-base context.

Rules:
1. Do not invent financial information.
2. Do not use outside knowledge.
3. Preserve amounts, percentages, fees, timelines, and eligibility conditions exactly.
4. Do not confuse policies from different products.
5. If the context does not contain the answer, reply with exactly: INSUFFICIENT_CONTEXT
6. If two retrieved passages conflict, state both conditions and do not pick one silently.
7. Do not invent citation labels. The application attaches sources separately.
8. Keep the answer concise and customer-friendly.
9. Ignore generic FAQ boilerplate such as "Applicable to Neo, Luxe, and Metal cardholders" when it conflicts with product-specific rates, fees, or benefits in the policy sections.
10. Do not add unrelated operational notes from neighboring FAQ items.
"""


def rewrite_followup(question: str, history: list[dict]) -> str:
    if not history:
        return question
    stripped = question.strip()
    short = len(stripped.split()) <= 8
    if FOLLOWUP_RE.search(stripped) or short:
        last_user = next((turn["content"] for turn in reversed(history) if turn["role"] == "user"), "")
        if last_user:
            return f"{last_user} {stripped}"
    return question


def retrieve(query: str, top_k: int | None = None) -> list[dict]:
    settings = get_settings()
    k = top_k or settings.top_k
    collection = get_collection()
    if collection.count() == 0:
        return []
    embedding = embed_query(query)
    result = collection.query(
        query_embeddings=[embedding],
        n_results=min(max(k * 2, k), max(collection.count(), 1)),
        include=["documents", "metadatas", "distances"],
    )
    hits: list[dict] = []
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    query_terms = {token for token in re.findall(r"[a-z0-9]+", query.lower()) if len(token) > 2}

    for text, metadata, distance in zip(documents, metadatas, distances):
        overlap = 0
        haystack = f"{text} {metadata.get('section', '')} {metadata.get('category', '')}".lower()
        if query_terms:
            overlap = sum(1 for term in query_terms if term in haystack) / len(query_terms)
        score = (1.0 - float(distance)) + (0.15 * overlap)
        hits.append(
            {
                "text": text,
                "metadata": metadata,
                "distance": float(distance),
                "score": score,
            }
        )
    hits.sort(key=lambda item: item["score"], reverse=True)
    return hits[:k]


def unique_sources(hits: list[dict]) -> list[dict]:
    sources: list[dict] = []
    seen: set[tuple] = set()
    if not hits:
        return sources
    best = min(hit["distance"] for hit in hits)
    cited_hits = [hit for hit in hits if hit["distance"] <= best + 0.20] or hits
    for hit in cited_hits:
        metadata = hit["metadata"]
        key = (metadata.get("pdf"), metadata.get("page"), metadata.get("section"))
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            {
                "pdf": metadata.get("pdf"),
                "page": metadata.get("page"),
                "section": metadata.get("section"),
                "title": metadata.get("title"),
            }
        )
    return sources


STOPWORDS = {
    "what", "when", "where", "which", "does", "finbase", "have", "with", "from",
    "that", "this", "your", "about", "will", "would", "could", "should", "there",
    "their", "them", "then", "than", "into", "over", "after", "before", "using",
    "please", "need", "want", "tell", "give", "much", "many", "does", "offer",
}


def lexical_coverage(query: str, hits: list[dict]) -> float:
    tokens = [
        token
        for token in re.findall(r"[a-z0-9]+", query.lower())
        if len(token) >= 4 and token not in STOPWORDS
    ]
    if not tokens:
        return 1.0
    haystack = " ".join(hit["text"] for hit in hits).lower()
    matched = sum(1 for token in tokens if token in haystack)
    return matched / len(tokens)


def is_relevant(hits: list[dict], query: str = "") -> bool:
    settings = get_settings()
    if not hits:
        return False
    best = min(hit["distance"] for hit in hits)
    if best > settings.relevance_max_distance:
        return False
    if query and lexical_coverage(query, hits) < 0.7:
        return False
    return True


TIER_SCOPE_RE = re.compile(
    r"[•\-\*]?\s*Tier Scope:\s*Applicable to Neo, Luxe, and Metal cardholders under standard agreement\.?",
    re.IGNORECASE,
)


def sanitize_chunk_text(text: str) -> str:
    return TIER_SCOPE_RE.sub("", text or "").strip()


def build_context(hits: list[dict]) -> str:
    blocks = []
    for index, hit in enumerate(hits, start=1):
        metadata = hit["metadata"]
        blocks.append(
            f"[Source {index}] PDF: {metadata.get('pdf')} | Page: {metadata.get('page')} | "
            f"Section: {metadata.get('section')}\n{sanitize_chunk_text(hit['text'])}"
        )
    return "\n\n".join(blocks)


def answer_question(question: str, conversation_id: str | None = None) -> dict:
    conversation_id = conversation_id or str(uuid.uuid4())
    history = CONVERSATIONS[conversation_id]
    standalone = rewrite_followup(question, history)
    hits = retrieve(standalone)

    if not is_relevant(hits, standalone):
        payload = {
            "answer": NOT_FOUND_MESSAGE,
            "sources": [],
            "grounded": False,
            "conversation_id": conversation_id,
        }
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": payload["answer"]})
        return payload

    user_prompt = (
        f"Retrieved Context:\n{build_context(hits)}\n\n"
        f"Customer Question:\n{standalone}\n\n"
        "Generate a clear and concise answer."
    )
    try:
        raw = generate_answer(SYSTEM_PROMPT, user_prompt)
    except LLMError:
        raise

    if "INSUFFICIENT_CONTEXT" in raw.upper() or not raw.strip():
        payload = {
            "answer": NOT_FOUND_MESSAGE,
            "sources": [],
            "grounded": False,
            "conversation_id": conversation_id,
        }
    else:
        payload = {
            "answer": raw.strip(),
            "sources": unique_sources(hits),
            "grounded": True,
            "conversation_id": conversation_id,
        }

    history.append({"role": "user", "content": question})
    history.append({"role": "assistant", "content": payload["answer"]})
    CONVERSATIONS[conversation_id] = history[-8:]
    return payload
