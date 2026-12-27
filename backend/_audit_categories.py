import json
import urllib.request

questions = [
    "My UPI transaction failed but money was deducted. When will I receive a refund?",
    "What is the minimum balance required for a FinBase Digital Savings Account?",
    "What is the foreclosure charge if I close my personal loan in 18 months?",
    "What Officially Valid Documents are accepted for KYC?",
]

for question in questions:
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/chat",
        data=json.dumps({"question": question}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as response:
        body = json.loads(response.read().decode("utf-8"))
    print("=" * 80)
    print(question)
    print("grounded", body.get("grounded"))
    print(body.get("answer")[:500])
    for source in body.get("sources") or []:
        print(" SRC", source.get("pdf"), source.get("page"), source.get("section")[:80])
