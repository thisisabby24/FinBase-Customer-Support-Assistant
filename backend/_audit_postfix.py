import json
import time
import urllib.request

BASE = "http://127.0.0.1:8000"


def chat(question, timeout=90):
    req = urllib.request.Request(
        BASE + "/api/chat",
        data=json.dumps({"question": question}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as response:
        body = json.loads(response.read().decode("utf-8"))
    return body, round(time.time() - start, 2)


questions = [
    "What is the foreign currency markup on the FinBase Luxe card?",
    "What is the foreign currency markup fee on the FinBase Metal card?",
    "What is the minimum fixed deposit amount?",
    "Does FinBase provide a home loan with a 30-year tenure?",
    "What is the weather in Mumbai today?",
]

for question in questions:
    body, elapsed = chat(question)
    print("=" * 80)
    print("Q:", question)
    print("elapsed", elapsed, "grounded", body.get("grounded"))
    print(body.get("answer"))
    for source in body.get("sources") or []:
        print(" SRC", source.get("pdf"), source.get("page"), source.get("section")[:90])
