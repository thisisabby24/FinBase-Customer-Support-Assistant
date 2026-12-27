from functools import lru_cache

import chromadb
from chromadb.api.models.Collection import Collection

from app.core.config import get_settings


@lru_cache
def get_client() -> chromadb.PersistentClient:
    settings = get_settings()
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(settings.chroma_dir))


def get_collection() -> Collection:
    settings = get_settings()
    client = get_client()
    return client.get_or_create_collection(
        name=settings.collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def reset_collection() -> None:
    settings = get_settings()
    client = get_client()
    try:
        client.delete_collection(settings.collection_name)
    except Exception:
        pass
    get_collection()
    get_client.cache_clear()
