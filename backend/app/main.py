from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.core.config import get_settings
from app.services.ingest import ingest_all


@asynccontextmanager
async def lifespan(_: FastAPI):
    ingest_all(force=False)
    yield


settings = get_settings()
app = FastAPI(
    title="FinBase Customer Support Assistant",
    description="RAG assistant grounded in the six FinBase policy PDFs.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(chat_router, prefix="/api")


@app.get("/")
def root() -> dict:
    return {"message": "FinBase Customer Support Assistant API", "docs": "/docs"}
