import json
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"


def post(path, payload, timeout=90):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
            return response.status, body, round(time.time() - start, 2)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {"detail": raw}
        return exc.code, body, round(time.time() - start, 2)


def get(path, timeout=20):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


print("HEALTH", get("/api/health"))

cases = [
    ("fd_min", "What is the minimum fixed deposit amount?"),
    ("upi_refund", "My UPI transaction failed but money was deducted. When will I receive a refund?"),
    ("luxe_fx", "What is the foreign currency markup on the FinBase Luxe card?"),
    ("savings_mab", "What is the minimum balance required for a FinBase Digital Savings Account?"),
    ("loan_fc", "What is the foreclosure charge if I close my personal loan in 18 months?"),
    ("kyc_ovd", "What Officially Valid Documents are accepted for KYC?"),
    ("home_loan", "Does FinBase provide a home loan with a 30-year tenure?"),
    ("weather", "What is the weather in Mumbai today?"),
    ("python", "How do I reverse a linked list in Python?"),
    ("crypto_price", "What is the current Bitcoin price in rupees?"),
]

for name, question in cases:
    status, body, elapsed = post("/api/chat", {"question": question})
    sources = body.get("sources") or []
    print("=" * 80)
    print(name, "status", status, "elapsed", elapsed, "grounded", body.get("grounded"))
    print("Q:", question)
    print("A:", (body.get("answer") or body.get("detail") or "")[:700])
    for source in sources[:5]:
        print("  SRC", source.get("pdf"), "p"+str(source.get("page")), source.get("section"))

# follow-up
status, first, elapsed = post("/api/chat", {"question": "What is the interest rate for a 1-year Fixed Deposit?"})
print("=" * 80)
print("follow_first", status, elapsed, first.get("answer", "")[:400])
status, second, elapsed = post(
    "/api/chat",
    {"question": "What about senior citizens?", "conversation_id": first.get("conversation_id")},
)
print("follow_second", status, elapsed, "same_id", second.get("conversation_id") == first.get("conversation_id"))
print(second.get("answer", "")[:500])
for source in (second.get("sources") or [])[:5]:
    print("  SRC", source.get("pdf"), "p"+str(source.get("page")), source.get("section"))
