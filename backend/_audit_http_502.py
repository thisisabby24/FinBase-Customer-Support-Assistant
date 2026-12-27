import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

from fastapi.testclient import TestClient
from app.main import app
from app.services import rag
from app.services.llm import LLMError


def boom(system_prompt, user_prompt):
    raise LLMError("Ollama is not reachable at http://127.0.0.1:1.")


rag.generate_answer = boom

with TestClient(app) as client:
    response = client.post("/api/chat", json={"question": "What is the minimum fixed deposit amount?"})
    print("status", response.status_code)
    print("body", response.json())
