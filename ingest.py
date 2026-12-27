"""Load the documents folder into the database.

uv run ingest.py            loads new and changed files, and forgets deleted ones
uv run ingest.py --reset    empties the database first
"""

import hashlib
import sys
import time
from pathlib import Path

import psycopg

from app import settings
from app.db import create_tables
from app.passages import FILE_TYPES, load
from app.search import embed_passages, reranker

BATCH = 32  # how many passages go to the embedding model at once


def fingerprint(content: bytes) -> str:
    """Changes when the file changes, or when a setting makes old passages useless."""
    config = f"{settings.EMBED_MODEL}|{settings.PASSAGE_CHARS}|"
    return hashlib.sha256(config.encode() + content).hexdigest()


def ingest(conn: psycopg.Connection, folder: Path) -> tuple[int, int]:
    """Bring the database in line with the folder. Returns how much it holds."""
    files = {
        path.relative_to(folder).as_posix(): path
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.suffix.lower() in FILE_TYPES
    }
    if not files:
        sys.exit(f"No .md, .txt or .pdf files in {folder}/. Run: uv run get_docs.py")

    create_tables(conn)
    conn.execute("DELETE FROM documents WHERE name <> ALL(%s)", [list(files)])
    known = dict(conn.execute("SELECT name, hash FROM documents").fetchall())

    for name, path in files.items():
        digest = fingerprint(path.read_bytes())
        if known.get(name) == digest:
            continue
        passages = load(path, name)
        if not passages:
            print(f"  {name}: no text found. Is it a scan? Skipped.")
            continue
        # The heading goes in too, because it says what the passage is about.
        texts = [f"{p.heading}\n{p.text}" for p in passages]
        vectors = []
        for i in range(0, len(texts), BATCH):
            vectors += embed_passages(texts[i : i + BATCH])

        # All or nothing: a crash can't leave half a document behind.
        with conn.transaction():
            conn.execute("DELETE FROM documents WHERE name = %s", [name])
            document = conn.execute(
                "INSERT INTO documents (name, hash) VALUES (%s, %s) RETURNING id",
                [name, digest],
            ).fetchone()[0]
            conn.cursor().executemany(
                "INSERT INTO passages (document_id, heading, url, text, embedding)"
                " VALUES (%s, %s, %s, %s, %s)",
                [
                    (document, p.heading, p.url, p.text, str(list(v)))
                    for p, v in zip(passages, vectors, strict=True)
                ],
            )
        print(f"  {name}: {len(passages)} passages")

    return conn.execute(
        "SELECT (SELECT count(*) FROM documents), (SELECT count(*) FROM passages)"
    ).fetchone()


def main() -> None:
    start = time.perf_counter()
    with psycopg.connect(settings.DATABASE_URL, autocommit=True) as conn:
        if "--reset" in sys.argv:
            conn.execute("DROP TABLE IF EXISTS passages, documents")
        documents, passages = ingest(conn, settings.DOCUMENTS)

    reranker()  # downloads the rerank model now, so the first question isn't slow
    seconds = time.perf_counter() - start
    print(f"Ready: {documents} documents, {passages} passages ({seconds:.0f} s)")


if __name__ == "__main__":
    main()
