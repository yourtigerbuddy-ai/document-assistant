"""The 50 test questions, and the database they are asked in."""

import json
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

from app import settings
from app.search import Hit, reranker
from get_docs import download
from ingest import ingest

FOLDER = Path(__file__).parent
DOCUMENTS = FOLDER / "documents"


@dataclass
class Question:
    id: str
    question: str
    answer: str | None  # the correct answer, or None: it must say "I don't know"
    document: str = ""
    proof: list[str] = field(default_factory=list)  # each of these proves the answer
    must_say: list[str] = field(default_factory=list)  # patterns, all must appear
    small: bool = False  # part of the short test that runs on GitHub


def load_questions(small: bool = False) -> list[Question]:
    text = (FOLDER / "questions.jsonl").read_text(encoding="utf-8")
    questions = [Question(**json.loads(line)) for line in text.splitlines()]
    return [q for q in questions if q.small or not small]


def proves(question: Question, hit: Hit) -> bool:
    """Does this passage hold the sentence that proves the answer?

    The test looks for the sentence and not for a passage number, so it still works
    when PASSAGE_CHARS changes and every passage is cut in another place.
    """
    text = " ".join(hit.text.split())
    return any(" ".join(proof.split()) in text for proof in question.proof)


def connect() -> psycopg.Connection:
    """Open the test database: only the 40 manual pages, apart from your documents.

    Each passage size gets its own set of tables, so switching back is instant.
    """
    tables = f"evals_{settings.PASSAGE_CHARS}"
    conn = psycopg.connect(
        settings.DATABASE_URL,
        autocommit=True,
        options=f"-c search_path={tables},public",
    )
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {tables}")
    if not DOCUMENTS.exists():
        download(DOCUMENTS)
    ingest(conn, DOCUMENTS)
    reranker()
    return conn
