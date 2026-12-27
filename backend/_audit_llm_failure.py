import os

os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:1"

from app.core.config import get_settings

get_settings.cache_clear()
from app.services.llm import LLMError, generate_answer

settings = get_settings()
print("provider", settings.llm_provider, "model", settings.llm_model, "base", settings.ollama_base_url)
try:
    generate_answer("sys", "user")
    print("UNEXPECTED_SUCCESS")
except LLMError as exc:
    print("LLMError", str(exc))
