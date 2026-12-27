from __future__ import annotations

import hashlib
import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

INDEX_VERSION = "sqlite-fts5-bm25-v2"
TOKEN_RE = re.compile(r"[A-Za-z0-9]+")
QUERY_STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "is", "are",
    "was", "were", "be", "been", "do", "does", "did", "can", "could", "would",
    "should", "will", "what", "when", "where", "which", "who", "whom", "how",
    "why", "i", "me", "my", "we", "our", "you", "your", "it", "its", "this",
    "that", "these", "those", "with", "from", "about", "into", "over", "after",
    "before", "using", "please", "need", "want", "tell", "give", "much", "many",
    "have", "has", "had", "there", "their", "them", "then", "than", "if", "any",
}

_LOCK = threading.Lock()


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    return connection


@lru_cache
def get_connection() -> sqlite3.Connection:
    settings = get_settings()
    return _connect(settings.sqlite_file)


def close_connection() -> None:
    if get_connection.cache_info().currsize:
        connection = get_connection()
        connection.close()
    get_connection.cache_clear()


def corpus_fingerprint(pdf_dir: Path, pdf_names: list[str]) -> str:
    parts = [INDEX_VERSION]
    for name in pdf_names:
        path = pdf_dir / name
        digest = hashlib.sha1(path.read_bytes()).hexdigest() if path.exists() else "missing"
        parts.append(f"{name}:{digest}")
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()


def _ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS index_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            chunk_id UNINDEXED,
            text,
            pdf UNINDEXED,
            title UNINDEXED,
            page UNINDEXED,
            section,
            category,
            doc_code UNINDEXED,
            tokenize = 'porter unicode61'
        );
        """
    )


def reset_index() -> None:
    with _LOCK:
        close_connection()
        settings = get_settings()
        db_path = settings.sqlite_file
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(db_path) + suffix) if suffix else db_path
            if candidate.exists():
                candidate.unlink()
        connection = get_connection()
        _ensure_schema(connection)
        connection.commit()


def index_is_ready(expected_fingerprint: str) -> bool:
    settings = get_settings()
    if not settings.sqlite_file.exists():
        return False
    with _LOCK:
        connection = get_connection()
        _ensure_schema(connection)
        meta = {
            row["key"]: row["value"]
            for row in connection.execute("SELECT key, value FROM index_meta")
        }
        count = connection.execute("SELECT COUNT(*) AS n FROM chunks_fts").fetchone()["n"]
    return (
        count > 0
        and meta.get("index_version") == INDEX_VERSION
        and meta.get("corpus_fingerprint") == expected_fingerprint
    )


def replace_chunks(records: list[dict], fingerprint: str) -> None:
    with _LOCK:
        connection = get_connection()
        _ensure_schema(connection)
        connection.execute("DELETE FROM chunks_fts")
        connection.execute("DELETE FROM index_meta")
        connection.executemany(
            """
            INSERT INTO chunks_fts (
                chunk_id, text, pdf, title, page, section, category, doc_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    record["id"],
                    record["text"],
                    record["metadata"]["pdf"],
                    record["metadata"]["title"],
                    record["metadata"]["page"],
                    record["metadata"]["section"],
                    record["metadata"]["category"],
                    record["metadata"]["doc_code"],
                )
                for record in records
            ],
        )
        pdfs = sorted({record["metadata"]["pdf"] for record in records})
        connection.executemany(
            "INSERT INTO index_meta(key, value) VALUES (?, ?)",
            [
                ("index_version", INDEX_VERSION),
                ("corpus_fingerprint", fingerprint),
                ("chunk_count", str(len(records))),
                ("pdfs", ",".join(pdfs)),
            ],
        )
        connection.commit()


def chunk_count() -> int:
    with _LOCK:
        connection = get_connection()
        _ensure_schema(connection)
        row = connection.execute("SELECT COUNT(*) AS n FROM chunks_fts").fetchone()
        return int(row["n"] if row else 0)


def indexed_pdfs() -> list[str]:
    with _LOCK:
        connection = get_connection()
        _ensure_schema(connection)
        rows = connection.execute("SELECT DISTINCT pdf FROM chunks_fts ORDER BY pdf").fetchall()
        return [row["pdf"] for row in rows if row["pdf"]]


def build_match_query(query: str) -> str:
    tokens = [token.lower() for token in TOKEN_RE.findall(query)]
    terms = [token for token in tokens if token not in QUERY_STOPWORDS and len(token) > 1]
    if not terms:
        terms = [token for token in tokens if len(token) > 1]
    unique: list[str] = []
    seen: set[str] = set()
    for term in terms:
        if term in seen:
            continue
        seen.add(term)
        unique.append(term)
    return " OR ".join(f'"{term}"' for term in unique)


def corpus_has_term(term: str) -> bool:
    token = (term or "").strip().lower()
    if not token:
        return False
    with _LOCK:
        connection = get_connection()
        _ensure_schema(connection)
        try:
            row = connection.execute(
                "SELECT 1 FROM chunks_fts WHERE chunks_fts MATCH ? LIMIT 1",
                (f'"{token}"',),
            ).fetchone()
        except sqlite3.OperationalError:
            return False
        return row is not None


def search(query: str, limit: int) -> list[dict]:
    match_query = build_match_query(query)
    if not match_query or limit <= 0:
        return []
    with _LOCK:
        connection = get_connection()
        _ensure_schema(connection)
        try:
            rows = connection.execute(
                """
                SELECT
                    chunk_id,
                    text,
                    pdf,
                    title,
                    page,
                    section,
                    category,
                    doc_code,
                    bm25(chunks_fts, 0.0, 8.0, 0.0, 0.0, 0.0, 1.5, 0.4, 0.0) AS rank
                FROM chunks_fts
                WHERE chunks_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (match_query, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
    hits: list[dict] = []
    for row in rows:
        raw_rank = float(row["rank"])
        score = -raw_rank
        hits.append(
            {
                "id": row["chunk_id"],
                "text": row["text"],
                "metadata": {
                    "pdf": row["pdf"],
                    "title": row["title"],
                    "page": int(row["page"]),
                    "section": row["section"],
                    "category": row["category"],
                    "doc_code": row["doc_code"],
                },
                "bm25": raw_rank,
                "score": score,
                "distance": 1.0 / (1.0 + max(score, 0.0)),
            }
        )
    return hits
