from functools import lru_cache

from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2

EMBEDDING_DIM = 384
EMBEDDING_MODEL_ID = "onnx-all-MiniLM-L6-v2"


@lru_cache
def get_embedding_model() -> ONNXMiniLM_L6_V2:
    return ONNXMiniLM_L6_V2()


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors = get_embedding_model()(texts)
    embeddings: list[list[float]] = []
    for vector in vectors:
        values = [float(value) for value in vector]
        if len(values) != EMBEDDING_DIM:
            raise RuntimeError(
                f"Expected {EMBEDDING_DIM}-dimensional embeddings, got {len(values)}."
            )
        embeddings.append(values)
    return embeddings


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
