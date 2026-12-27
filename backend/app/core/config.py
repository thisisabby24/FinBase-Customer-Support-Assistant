from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: str = "gemini"
    llm_api_key: str = ""
    llm_model: str = "gemini-3.8-flash"
    ollama_base_url: str = "http://127.0.0.1:11434"

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_path: str = str(BACKEND_DIR / "chroma_db")
    pdf_dir: str = str(BACKEND_DIR / "data" / "pdfs")
    collection_name: str = "finbase_kb"
    top_k: int = 5
    relevance_max_distance: float = 0.72
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def chroma_dir(self) -> Path:
        path = Path(self.chroma_path)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path

    @property
    def pdf_directory(self) -> Path:
        path = Path(self.pdf_dir)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
