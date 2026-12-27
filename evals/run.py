"""Test 2: ask the assistant every question and save its answers.

uv run python -m evals.run first                    all 50 questions
PROMPT=careful uv run python -m evals.run careful   the same with another prompt
"""

import json
import re
import sys
import time
from pathlib import Path

import psycopg

from app import settings
from app.answer import answer
from app.search import search
from evals.questions import FOLDER, Question, connect, load_questions, proves

RESULTS = FOLDER / "results"


def result_file(name: str) -> Path:
    if not re.fullmatch(r"[\w.-]+", name):
        sys.exit("Use only letters, numbers, dots, - and _ in the name.")
    return RESULTS / f"{name}.json"


def load_result(name: str) -> dict:
    file = result_file(name)
    if not file.exists():
        names = ", ".join(sorted(f.stem for f in RESULTS.glob("*.json"))) or "none yet"
        sys.exit(f"No results called {name}. Saved: {names}")
    return json.loads(file.read_text(encoding="utf-8"))


def save_result(name: str, result: dict) -> None:
    RESULTS.mkdir(exist_ok=True)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    result_file(name).write_text(text + "\n", encoding="utf-8")


def says_it(question: Question, text: str) -> bool:
    """A quick check without a second model: are the key words in the answer?"""
    return all(re.search(p, text, re.IGNORECASE) for p in question.must_say)


def ask_all(conn: psycopg.Connection, questions: list[Question]) -> list[dict]:
    rows = []
    for number, q in enumerate(questions, start=1):
        start = time.perf_counter()
        hits = search(conn, q.question)
        given = answer(q.question, hits)
        declined = not given.sources
        rows.append(
            {
                "id": q.id,
                "question": q.question,
                "correct_answer": q.answer,
                "found": any(proves(q, hit) for hit in hits) if q.answer else None,
                "declined": declined,
                "answer": given.text,
                # For a question without an answer, "I don't know" is the right one.
                "key_words": says_it(q, given.text) if q.answer else declined,
                "sources": [
                    {
                        "number": s.number,
                        "heading": s.passage.heading,
                        "text": s.passage.text,
                    }
                    for s in given.sources
                ],
                "seconds": round(time.perf_counter() - start, 1),
            }
        )
        mark = "ok  " if rows[-1]["key_words"] else "FAIL"
        print(f"{number:3}/{len(questions)} {mark} {q.id}", flush=True)
    return rows


def describe() -> dict:
    return {
        "model": settings.MODEL,
        "prompt": settings.PROMPT,
        "passage_chars": settings.PASSAGE_CHARS,
    }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    name = sys.argv[1]
    result_file(name)  # stops now if the name is not usable
    with connect() as conn:
        rows = ask_all(conn, load_questions())
    save_result(name, {"settings": describe(), "rows": rows})

    good = sum(row["key_words"] for row in rows)
    print(f"\nKey words right: {good} of {len(rows)}")
    print(f"Saved as {name}. Now run: uv run python -m evals.judge {name}")


if __name__ == "__main__":
    main()
