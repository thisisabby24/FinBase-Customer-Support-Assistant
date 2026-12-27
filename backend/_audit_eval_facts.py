import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent
questions = json.loads((ROOT / "data" / "eval_questions.json").read_text(encoding="utf-8"))
print("num_questions", len(questions))
print("ids", [q["id"] for q in questions])

for item in questions:
    if not item.get("answerable"):
        print(item["id"], "UNANSWERABLE", item["question"])
        continue
    pdf = ROOT / "data" / "pdfs" / item["expected_pdf"]
    doc = pymupdf.open(pdf)
    text = "\n".join(page.get_text("text") for page in doc)
    doc.close()
    missing = []
    for fact in item.get("expected_facts") or []:
        hay = text.lower().replace("i", "₹")  # extraction artifact only for presence check of amounts nearby
        # check both raw and rupee-restored forms
        raw_ok = fact.lower() in text.lower() or fact in text
        restored = text.replace("I", "₹")
        rest_ok = fact.lower() in restored.lower() or fact in restored
        if not (raw_ok or rest_ok):
            missing.append(fact)
    section_ok = (item.get("expected_section") or "").lower() in text.lower() or item.get("expected_section") == "FAQ"
    print(item["id"], item["expected_pdf"], "section_token", item.get("expected_section"), "section_found", section_ok, "missing_facts", missing)
