"""See what each search method finds for the same question.

uv run compare.py "How do I return a 404?"
"""

import sys

import psycopg

from app import settings
from app.search import Hit, fuse, keyword_search, rerank, vector_search


def show(title: str, hits: list[Hit]) -> None:
    print(f"\n{title}")
    for place, hit in enumerate(hits[: settings.TOP], start=1):
        print(f"  {place}. {hit.score:7.3f}  {hit.heading}")
    if not hits:
        print("  nothing found")


question = " ".join(sys.argv[1:]) or "How do I return a 404?"
print(f"Question: {question}")

with psycopg.connect(settings.DATABASE_URL) as conn:
    by_meaning = vector_search(conn, question)
    by_word = keyword_search(conn, question)

both = fuse(by_meaning, by_word)
best = rerank(question, both[: settings.CANDIDATES])

show("By meaning (vectors)", by_meaning)
show("By keyword", by_word)
show("Both, joined by place", both)
show("Both, then reranked", best)

if not best or best[0].score < settings.MIN_SCORE:
    print(
        f"\nThe best score is below {settings.MIN_SCORE:g}, so the assistant will decline."
    )
