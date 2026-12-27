import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.llm import LLMError
from app.services.rag import answer_question
from app.services.vector_store import get_collection

router = APIRouter()
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    conversation_id: str | None = None


class SourceItem(BaseModel):
    pdf: str
    page: int
    section: str
    title: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceItem]
    grounded: bool
    conversation_id: str


@router.get("/health")
def health() -> dict:
    collection = get_collection()
    metadatas = collection.get(include=["metadatas"]).get("metadatas") or []
    pdfs = sorted({item.get("pdf") for item in metadatas if item and item.get("pdf")})
    return {
        "status": "ok",
        "chunks": collection.count(),
        "pdfs": pdfs,
    }


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question cannot be empty.")
    try:
        result = answer_question(question, payload.conversation_id)
    except LLMError as exc:
        logger.exception("LLM error while answering question")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to answer question")
        raise HTTPException(status_code=500, detail=f"Failed to answer question: {exc}") from exc
    return ChatResponse(**result)
