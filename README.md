# FinBase RAG Customer Support Assistant

FinBase customer-support assistant that answers questions from the six supplied policy PDFs. The system retrieves relevant passages first, then generates a grounded answer with PDF, page, and section citations. If the knowledge base does not contain the answer, it returns a clear not-found response.

## Architecture

```mermaid
flowchart LR
  PDFs[Six FinBase PDFs] --> Extract[PyMuPDF extract]
  Extract --> Clean[Clean and restore currency]
  Clean --> Chunk[Section and FAQ chunks]
  Chunk --> Embed[MiniLM embeddings]
  Embed --> Store[ChromaDB persistent]
  User[React Vite UI] --> API[FastAPI]
  API --> Store
  Store --> Prompt[Grounded prompt]
  Prompt --> LLM[Env-configured LLM]
  LLM --> API
  API --> User
```

Query flow: user question → optional follow-up rewrite → Chroma retrieval → relevance/abstention check → LLM answer from retrieved context → citations from chunk metadata.

## Dataset

The knowledge base is the six PDFs in `backend/data/pdfs/`:

| File | Document |
| --- | --- |
| `sample_1.pdf` | Fixed Deposits & Wealth Products Master Guidelines |
| `sample_2.pdf` | Payments, UPI & Refund Settlement SOP |
| `sample_3.pdf` | Credit Cards Handbook |
| `sample_4.pdf` | Digital Savings Accounts Manual |
| `sample_5.pdf` | Personal Loans Master Policy |
| `sample_6.pdf` | KYC, Compliance & Security |

All six documents are effective 1 October 2026. Each file has unique policy sections, repeated operational filler, a master table, and a 100-item FAQ that repeats a smaller set of questions.

## RAG pipeline

1. **Load.** Copy the six PDFs and extract every page with PyMuPDF.
2. **Clean.** Normalize whitespace and restore the rupee glyph. PDF extraction maps the missing currency symbol to `I` before digits; amounts themselves are unchanged.
3. **Chunk.** Split on section headings and FAQ items so each FAQ keeps its question and answer. Near-duplicate repeated sections and FAQs are dropped when the fingerprint matches.
4. **Embed.** ONNX `all-MiniLM-L6-v2` embeds both documents and queries as 384-dimensional cosine vectors.
5. **Store.** ChromaDB persists vectors in `backend/chroma_db/` with cosine distance. Metadata stored with each chunk: PDF filename, title, page, section, category, and document code.
6. **Retrieve.** Top 5 chunks after a keyword-overlap rerank of a wider candidate set.
7. **Abstain.** If the best hit is too distant, or query-term coverage in the retrieved text is below 0.70, the API returns a not-found response.
8. **Generate.** The LLM is instructed to answer only from retrieved context, preserve numbers and conditions, surface both sides of a conflict, and reply `INSUFFICIENT_CONTEXT` when the passages do not contain the answer.
9. **Cite.** Sources are built from retrieved metadata, not from the model.

Follow-up questions such as “What about senior citizens?” are rewritten with the previous user question, then retrieved again. Conversation history is kept in memory by `conversation_id` and is used only to interpret the follow-up.

### Why this stack

- FastAPI keeps the API small and typed.
- PyMuPDF extracts page-level text needed for citations.
- ONNX MiniLM is local, small, and sufficient for this closed corpus.
- ChromaDB provides persistent local vector search without a hosted database.
- The LLM provider, model, and key come from environment variables. Deployment uses Gemini; Ollama remains available for local use.
- React + Vite provides a customer-facing chat UI separate from the API.

## API

Base URL (local): `http://127.0.0.1:8000`

Interactive docs: `http://127.0.0.1:8000/docs`

### `GET /api/health`

```json
{
  "status": "ok",
  "chunks": 221,
  "pdfs": ["sample_1.pdf", "sample_2.pdf", "sample_3.pdf", "sample_4.pdf", "sample_5.pdf", "sample_6.pdf"]
}
```

### `POST /api/chat`

Request:

```json
{
  "question": "What is the minimum fixed deposit amount?",
  "conversation_id": "optional-existing-id"
}
```

Response:

```json
{
  "answer": "...",
  "sources": [
    {
      "pdf": "sample_1.pdf",
      "page": 1,
      "section": "Section 1: ...",
      "title": "FinBase Fixed Deposits & Wealth Products Master Guidelines"
    }
  ],
  "grounded": true,
  "conversation_id": "..."
}
```

Empty questions return HTTP 422. LLM failures return HTTP 502.

## Local setup

Python 3.11 and Node.js are required. Copy `backend/.env.example` to `backend/.env`, then set `LLM_PROVIDER=gemini` and `LLM_API_KEY`. Keep `EMBEDDING_MODEL=onnx-all-MiniLM-L6-v2`. Ollama can still be used locally.

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On startup the API indexes the six PDFs into ChromaDB if the collection is empty or the stored embedding-model metadata does not match.

### Frontend

```bash
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

### Environment variables

Backend (`backend/.env`):

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | `ollama`, `gemini`, or `openai` |
| `LLM_API_KEY` | Required for Gemini or OpenAI |
| `LLM_MODEL` | Model name, for example `gemini-3.8-flash` or `qwen3.5-text:4b` |
| `OLLAMA_BASE_URL` | Local Ollama URL |
| `EMBEDDING_MODEL` | ONNX MiniLM embedding model id |
| `CHROMA_PATH` | Persistent Chroma directory |
| `PDF_DIR` | Directory containing the six PDFs |
| `TOP_K` | Retrieved chunks per question |
| `RELEVANCE_MAX_DISTANCE` | Abstention distance threshold |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins |

Frontend (`frontend/.env`):

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | FastAPI base URL |

Never commit `.env` files or API keys.

## Evaluation

`backend/data/eval_questions.json` contains 28 questions covering all six PDFs, numeric and conditional items, paraphrases, one cross-document UPI question, loan foreclosure, and one unsupported home-loan question.

Run:

```bash
cd backend
python -m app.eval.evaluate
```

This writes `backend/data/eval_results.json`.

Retrieval metrics at K=5:

- **Precision@K:** share of retrieved chunks judged relevant
- **Recall@K:** 1 if at least one relevant chunk is retrieved, else 0
- **MRR:** reciprocal rank of the first relevant chunk

A retrieved chunk is relevant when it comes from the expected PDF and either matches the expected section or contains the expected facts.

Answer metrics:

- **Answer correctness:** expected facts present in the generated answer
- **Citation accuracy:** at least one source from the expected PDF
- **Groundedness:** answer is grounded and contains at least one expected fact
- **Abstention accuracy:** unsupported questions return a not-found response

Measured results from the latest local run (`backend/data/eval_results.json`, K=5, 28 questions, local Ollama `qwen3.5-text:4b`):

| Metric | Score |
| --- | --- |
| Precision@5 | 0.704 |
| Recall@5 | 1.000 |
| MRR | 0.963 |
| Answer correctness | 1.000 |
| Citation accuracy | 1.000 |
| Groundedness | 1.000 |
| Abstention accuracy | 1.000 |

## Tests

```bash
python -m pytest -q
```

Backend tests cover health, empty-question rejection, citation fields, abstention, and follow-up conversation IDs.

## Deployment

Production backend start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

`render.yaml` defines:

- a Python web service for the FastAPI API
- a static site for the Vite production build

Set these on the host:

- Backend: `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.8-flash`, `LLM_API_KEY`, `EMBEDDING_MODEL=onnx-all-MiniLM-L6-v2`, `CORS_ORIGINS` (the public frontend URL)
- Frontend: `VITE_API_BASE_URL` (the public API URL)

On API startup, Chroma is rebuilt from the PDFs if the collection is empty or the embedding-model metadata does not match. After deploy, confirm `/api/health` lists all six PDFs and that `/api/chat` still answers after a restart.

A public URL is preferred for submission. If host credentials are not available in this workspace, deploy with the Render settings above and paste the live URLs into the submission section.

## Limitations

- The PDFs contain internal conflicts (loan FAQ citations vs Section 6, UPI TAT wording, Luxe fee-waiver year, truncated amounts). The assistant is instructed to report both retrieved statements and keep both citations.
- Some policy amounts are truncated in the source PDFs and are not completed from outside knowledge.
- Conversation memory is in-process and resets when the API restarts.
- Local Ollama generation quality depends on the configured model.
- Chroma data is local to the running instance unless a persistent disk is attached.

## Future improvements

- Persist conversations outside process memory
- Add a hosted embedding/LLM option for always-on public demos
- Expand the evaluation set with more conflict-sensitive questions

## Submission

- GitHub repository: `GITHUB_URL_PLACEHOLDER`
- Public application URL: `PUBLIC_APP_URL_PLACEHOLDER`
- Public API URL: `PUBLIC_API_URL_PLACEHOLDER`
- Explanation video (max 5 minutes), Google Drive: `GOOGLE_DRIVE_VIDEO_URL_PLACEHOLDER`

Google Drive folder plan: create a folder named `ARTH-FinBase-Assignment-Submission`, upload the 5-minute demo video and any files that should not live only on GitHub, then share a view link and paste it above.

Do not commit secrets. `.env`, `node_modules`, virtualenvs, and `backend/chroma_db` are gitignored.
