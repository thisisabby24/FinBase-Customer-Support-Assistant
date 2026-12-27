from app.services.ingest import ingest_all
from app.services.rag import retrieve, lexical_coverage, is_relevant
from app.services.vector_store import get_collection

print("ingest_again", ingest_all(force=False))
print("count_after_reingest", get_collection().count())

queries = [
    "What is the minimum fixed deposit amount?",
    "My UPI transaction failed but money was deducted. When will I receive a refund?",
    "What is the foreign currency markup fee on the FinBase Metal card?",
    "What is the minimum balance required for a FinBase Digital Savings Account?",
    "What is the foreclosure charge if I close my personal loan in 18 months?",
    "What Officially Valid Documents are accepted for KYC?",
    "Does FinBase provide a home loan with a 30-year tenure?",
    "What is the weather in Mumbai today?",
]

for query in queries:
    hits = retrieve(query)
    print("=" * 80)
    print("Q:", query)
    print("coverage", round(lexical_coverage(query, hits), 2), "relevant", is_relevant(hits, query))
    for hit in hits:
        meta = hit["metadata"]
        print(
            f"  {meta.get('pdf')} p{meta.get('page')} dist={hit['distance']:.3f} "
            f"{meta.get('section', '')[:90]}"
        )
        print("   ", " ".join(hit["text"].split())[:180])
