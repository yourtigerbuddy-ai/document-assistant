"""Steps 2 to 4: find the passages that can answer a question."""

from dataclasses import dataclass
from functools import lru_cache

import httpx
import ollama
import psycopg
from fastembed.rerank.cross_encoder import TextCrossEncoder
from psycopg.rows import class_row

from app import settings

client = ollama.Client(host=settings.OLLAMA_URL, timeout=httpx.Timeout(300, connect=5))


@dataclass
class Hit:
    id: int
    heading: str
    url: str
    text: str
    score: float  # higher is better; each search method has its own scale


def embed_passages(passages: list[str]) -> list[list[float]]:
    """Turn texts into lists of numbers. Similar meanings give similar numbers."""
    return client.embed(model=settings.EMBED_MODEL, input=passages).embeddings


def embed_question(question: str) -> list[float]:
    # This model was trained to see an instruction before a question, not before
    # a passage. https://huggingface.co/Qwen/Qwen3-Embedding-0.6B
    task = "Given a question, retrieve passages from the documents that answer it"
    return embed_passages([f"Instruct: {task}\nQuery:{question}"])[0]


def vector_search(conn: psycopg.Connection, question: str) -> list[Hit]:
    """Search by meaning. Finds passages that use other words than the question."""
    sql = """
        SELECT id, heading, url, text, 1 - (embedding <=> %(v)s::vector) AS score
        FROM passages ORDER BY embedding <=> %(v)s::vector LIMIT %(n)s
    """
    values = {"v": str(list(embed_question(question))), "n": settings.CANDIDATES}
    with conn.cursor(row_factory=class_row(Hit)) as cursor:
        return cursor.execute(sql, values).fetchall()


def keyword_search(conn: psycopg.Connection, question: str) -> list[Hit]:
    """Search by word. Finds exact names, codes and numbers."""
    # plainto_tsquery joins the words with & (all must appear). A question has too
    # many words for that, so | (any may appear) replaces it, and the rank sorts.
    sql = """
        SELECT id, heading, url, text, ts_rank_cd(words, query) AS score
        FROM passages, (
            SELECT replace(plainto_tsquery('english', %(q)s)::text, '&', '|')::tsquery
        ) AS q (query)
        WHERE words @@ query ORDER BY score DESC, id LIMIT %(n)s
    """
    values = {"q": question.replace("\x00", " "), "n": settings.CANDIDATES}
    with conn.cursor(row_factory=class_row(Hit)) as cursor:
        return cursor.execute(sql, values).fetchall()


def fuse(*rankings: list[Hit]) -> list[Hit]:
    """Join several rankings into one (reciprocal rank fusion).

    The scores of two methods can't be compared, but the places can. Each list
    gives a passage 1 / (60 + place) points, so being high in both lists wins.
    """
    points: dict[int, float] = {}
    hits: dict[int, Hit] = {}
    for ranking in rankings:
        for place, hit in enumerate(ranking, start=1):
            points[hit.id] = points.get(hit.id, 0) + 1 / (60 + place)
            hits[hit.id] = hit
    best = sorted(points, key=points.__getitem__, reverse=True)
    return [Hit(**{**vars(hits[i]), "score": points[i]}) for i in best]


@lru_cache
def reranker() -> TextCrossEncoder:
    """Load the model once. It is small and runs on the processor, not the GPU."""
    return TextCrossEncoder(settings.RERANK_MODEL, cache_dir=settings.MODEL_CACHE)


def rerank(question: str, hits: list[Hit]) -> list[Hit]:
    """Read the question and each passage together, and sort by how well they fit.

    This is more exact than comparing numbers made separately, but too slow for
    every passage. So search picks the candidates and this picks the best ones.
    """
    if not hits:
        return []
    texts = [f"{hit.heading}\n{hit.text}" for hit in hits]
    scores = reranker().rerank(question, texts)
    scored = [
        Hit(**{**vars(hit), "score": float(score)})
        for hit, score in zip(hits, scores, strict=True)
    ]
    return sorted(scored, key=lambda hit: hit.score, reverse=True)


def search(conn: psycopg.Connection, question: str) -> list[Hit]:
    """The full search: both methods, joined, then reranked."""
    candidates = fuse(vector_search(conn, question), keyword_search(conn, question))
    return rerank(question, candidates[: settings.CANDIDATES])[: settings.TOP]
