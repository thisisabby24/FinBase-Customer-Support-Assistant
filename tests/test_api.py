import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

from app.main import app  # noqa: E402
from app.services.ingest import ingest_all  # noqa: E402
from app.services import rag  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _index_kb():
    ingest_all(force=False)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["chunks"] > 0
    assert set(payload["pdfs"]) == {
        "sample_1.pdf",
        "sample_2.pdf",
        "sample_3.pdf",
        "sample_4.pdf",
        "sample_5.pdf",
        "sample_6.pdf",
    }


def test_empty_question_rejected(client):
    response = client.post("/api/chat", json={"question": "   "})
    assert response.status_code == 422


def test_chat_response_shape_and_citations(client, monkeypatch):
    def fake_generate(system_prompt, user_prompt):
        return "The minimum Fixed Deposit amount is ₹1,000."

    monkeypatch.setattr(rag, "generate_answer", fake_generate)
    response = client.post(
        "/api/chat",
        json={"question": "What is the minimum fixed deposit amount?"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is True
    assert payload["conversation_id"]
    assert payload["sources"]
    source = payload["sources"][0]
    assert source["pdf"].endswith(".pdf")
    assert isinstance(source["page"], int)
    assert source["section"]
    assert "1,000" in payload["answer"]


def test_unsupported_question_abstains(client, monkeypatch):
    def fake_generate(system_prompt, user_prompt):
        return "INSUFFICIENT_CONTEXT"

    monkeypatch.setattr(rag, "generate_answer", fake_generate)
    response = client.post(
        "/api/chat",
        json={"question": "Does FinBase provide a home loan with a 30-year tenure?"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is False
    assert payload["sources"] == []
    assert "couldn't find" in payload["answer"].lower()


def test_followup_keeps_conversation_id(client, monkeypatch):
    def fake_generate(system_prompt, user_prompt):
        return "Senior citizens receive 8.00% p.a. on a 1 to 2-year FD."

    monkeypatch.setattr(rag, "generate_answer", fake_generate)
    first = client.post(
        "/api/chat",
        json={"question": "What is the interest rate for a 1-year Fixed Deposit?"},
    )
    conversation_id = first.json()["conversation_id"]
    rewritten = rag.rewrite_followup(
        "What about senior citizens?",
        rag.CONVERSATIONS[conversation_id],
    )
    assert "1-year Fixed Deposit" in rewritten
    second = client.post(
        "/api/chat",
        json={
            "question": "What about senior citizens?",
            "conversation_id": conversation_id,
        },
    )
    assert second.status_code == 200
    assert second.json()["conversation_id"] == conversation_id
    assert second.json()["grounded"] is True
