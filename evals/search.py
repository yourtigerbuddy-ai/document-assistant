"""Test 1: how often does the search find the passage that proves the answer?

uv run python -m evals.search
"""

from app import settings
from app.search import Hit, fuse, keyword_search, rerank, vector_search
from evals.questions import connect, load_questions, proves


def main() -> None:
    questions = [q for q in load_questions() if q.answer]
    found: dict[str, list[int]] = {}  # method: the place of the proof, 0 is missing
    with connect() as conn:
        for q in questions:
            by_meaning = vector_search(conn, q.question)
            by_word = keyword_search(conn, q.question)
            both = fuse(by_meaning, by_word)
            lists: dict[str, list[Hit]] = {
                "By meaning": by_meaning,
                "By keyword": by_word,
                "Both, joined": both,
                "Both, reranked": rerank(q.question, both[: settings.CANDIDATES]),
            }
            for method, hits in lists.items():
                places = [n for n, hit in enumerate(hits, 1) if proves(q, hit)]
                found.setdefault(method, []).append(places[0] if places else 0)

    print(f"\n{len(questions)} questions, passages up to {settings.PASSAGE_CHARS}")
    print(f"{'':16}{'first place':>13}{f'in the top {settings.TOP}':>15}")
    for method, places in found.items():
        first = sum(place == 1 for place in places)
        top = sum(0 < place <= settings.TOP for place in places)
        print(f"{method:16}{first:>10} ({first / len(places):.0%})"[:32], end="")
        print(f"{top:>8} ({top / len(places):.0%})")

    print(f"\nNot in the top {settings.TOP} after reranking:")
    for q, place in zip(questions, found["Both, reranked"], strict=True):
        if not 0 < place <= settings.TOP:
            where = f"place {place}" if place else "not found"
            print(f"  {q.id:20} {where:10} {q.question}")


if __name__ == "__main__":
    main()
