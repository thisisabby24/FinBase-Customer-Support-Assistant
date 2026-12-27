from __future__ import annotations

import json
from pathlib import Path

from app.core.config import BACKEND_DIR, get_settings
from app.services.ingest import ingest_all
from app.services.rag import answer_question, retrieve

EVAL_PATH = BACKEND_DIR / "data" / "eval_questions.json"
RESULTS_PATH = BACKEND_DIR / "data" / "eval_results.json"


def is_relevant_hit(hit: dict, item: dict) -> bool:
    if not item.get("answerable"):
        return False
    metadata = hit["metadata"]
    if metadata.get("pdf") != item.get("expected_pdf"):
        return False
    expected_section = (item.get("expected_section") or "").lower()
    section = (metadata.get("section") or "").lower()
    text = (hit.get("text") or "").lower().replace("₹", "")
    if expected_section and (expected_section in section or expected_section in text):
        return True
    facts = item.get("expected_facts") or []
    if facts and all(fact.lower().replace(",", "") in text.replace(",", "") or fact.lower() in text for fact in facts):
        return True
    return not expected_section


def fact_coverage(answer: str, facts: list[str]) -> float:
    if not facts:
        return 1.0
    haystack = answer.lower().replace("₹", "").replace(",", "")
    hits = 0
    for fact in facts:
        needle = fact.lower().replace("₹", "").replace(",", "")
        if needle in haystack or fact.lower() in answer.lower():
            hits += 1
    return hits / len(facts)


def evaluate(k: int | None = None, run_generation: bool = True) -> dict:
    settings = get_settings()
    k = k or settings.top_k
    ingest_all(force=False)
    questions = json.loads(EVAL_PATH.read_text(encoding="utf-8"))

    retrieval_rows = []
    answer_rows = []
    precision_scores = []
    recall_scores = []
    reciprocal_ranks = []

    for item in questions:
        hits = retrieve(item["question"], top_k=k)
        relevant_flags = [is_relevant_hit(hit, item) for hit in hits]
        relevant_retrieved = sum(1 for flag in relevant_flags if flag)
        if item.get("answerable"):
            precision = relevant_retrieved / k
            recall = 1.0 if relevant_retrieved > 0 else 0.0
            rr = 0.0
            for rank, flag in enumerate(relevant_flags, start=1):
                if flag:
                    rr = 1.0 / rank
                    break
            precision_scores.append(precision)
            recall_scores.append(recall)
            reciprocal_ranks.append(rr)
        else:
            precision = None
            recall = None
            rr = None

        retrieval_rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "precision_at_k": precision,
                "recall_at_k": recall,
                "reciprocal_rank": rr,
                "retrieved": [
                    {
                        "pdf": hit["metadata"].get("pdf"),
                        "page": hit["metadata"].get("page"),
                        "section": hit["metadata"].get("section"),
                        "distance": hit["distance"],
                    }
                    for hit in hits
                ],
            }
        )

        if run_generation:
            result = answer_question(item["question"], conversation_id=f"eval-{item['id']}")
            answer = result["answer"]
            if item.get("answerable"):
                correctness = fact_coverage(answer, item.get("expected_facts") or [])
                citation_ok = any(
                    source.get("pdf") == item.get("expected_pdf") for source in result["sources"]
                )
                grounded = bool(result["grounded"]) and correctness > 0
                abstained = False
            else:
                abstained = (not result["grounded"]) or ("couldn't find" in answer.lower())
                correctness = 1.0 if abstained else 0.0
                citation_ok = True
                grounded = True
            answer_rows.append(
                {
                    "id": item["id"],
                    "question": item["question"],
                    "answer": answer,
                    "sources": result["sources"],
                    "grounded": result["grounded"],
                    "correctness": correctness,
                    "citation_ok": citation_ok,
                    "abstained": abstained if not item.get("answerable") else False,
                    "answerable": item.get("answerable"),
                }
            )

    summary = {
        "k": k,
        "num_questions": len(questions),
        "num_answerable": sum(1 for item in questions if item.get("answerable")),
        "precision_at_k": sum(precision_scores) / len(precision_scores) if precision_scores else 0.0,
        "recall_at_k": sum(recall_scores) / len(recall_scores) if recall_scores else 0.0,
        "mrr": sum(reciprocal_ranks) / len(reciprocal_ranks) if reciprocal_ranks else 0.0,
    }
    if answer_rows:
        answerable_rows = [row for row in answer_rows if row["answerable"]]
        unanswerable_rows = [row for row in answer_rows if not row["answerable"]]
        summary["answer_correctness"] = (
            sum(row["correctness"] for row in answerable_rows) / len(answerable_rows)
            if answerable_rows
            else 0.0
        )
        summary["citation_accuracy"] = (
            sum(1 for row in answerable_rows if row["citation_ok"]) / len(answerable_rows)
            if answerable_rows
            else 0.0
        )
        summary["groundedness"] = (
            sum(1 for row in answerable_rows if row["grounded"]) / len(answerable_rows)
            if answerable_rows
            else 0.0
        )
        summary["abstention_accuracy"] = (
            sum(1 for row in unanswerable_rows if row["abstained"]) / len(unanswerable_rows)
            if unanswerable_rows
            else 0.0
        )

    payload = {"summary": summary, "retrieval": retrieval_rows, "answers": answer_rows}
    RESULTS_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    results = evaluate()
    print(json.dumps(results["summary"], indent=2))
