from functools import lru_cache

import chromadb
from chromadb.api.models.Collection import Collection

from app.core.config import get_settings
from app.services.embeddings import EMBEDDING_DIM


@lru_cache
def get_client() -> chromadb.PersistentClient:
    settings = get_settings()
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(settings.chroma_dir))


def collection_metadata() -> dict:
    settings = get_settings()
    return {
        "hnsw:space": "cosine",
        "embedding_model": settings.embedding_model,
        "embedding_dim": EMBEDDING_DIM,
    }


def collection_is_compatible(collection: Collection) -> bool:
    metadata = collection.metadata or {}
    expected = collection_metadata()
    try:
        stored_dim = int(metadata.get("embedding_dim") or 0)
    except (TypeError, ValueError):
        return False
    return (
        metadata.get("hnsw:space") == "cosine"
        and metadata.get("embedding_model") == expected["embedding_model"]
        and stored_dim == EMBEDDING_DIM
    )


def get_collection() -> Collection:
    settings = get_settings()
    client = get_client()
    return client.get_or_create_collection(
        name=settings.collection_name,
        metadata=collection_metadata(),
        embedding_function=None,
    )


def reset_collection() -> None:
    settings = get_settings()
    client = get_client()
    try:
        client.delete_collection(settings.collection_name)
    except Exception:
        pass
    get_client.cache_clear()
    get_collection()
