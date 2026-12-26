"""These tests need the database: docker compose up -d db

Everything happens in one transaction that is undone at the end, so they don't
touch your documents.
"""

import psycopg
import pytest

from app import search, settings
from app.db import create_tables


@pytest.fixture
def conn():
    try:
        connection = psycopg.connect(settings.DATABASE_URL, connect_timeout=2)
    except psycopg.OperationalError:
        pytest.skip("The database is not running.")
    with connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        connection.execute("CREATE SCHEMA test_run")
        connection.execute("SET search_path TO test_run, public")
        create_tables(connection)
        connection.execute("INSERT INTO documents (name, hash) VALUES ('a', 'x')")
        for place, text in enumerate(["Cats sleep all day.", "Error E4711: no paper."]):
            connection.execute(
                "INSERT INTO passages (document_id, heading, url, text, embedding)"
                " SELECT id, 'Heading', '/files/a', %s, %s FROM documents",
                [text, str(vector(place))],
            )
        yield connection
        connection.rollback()


def vector(place):
    return [1.0 if i == place else 0.0 for i in range(settings.EMBED_SIZE)]


def test_vector_search_puts_the_closest_passage_first(conn, monkeypatch):
    monkeypatch.setattr(search, "embed_question", lambda _: vector(1))
    hits = search.vector_search(conn, "printer problem")
    assert hits[0].text.startswith("Error") and hits[0].score == pytest.approx(1)


def test_keyword_search_finds_an_exact_code(conn):
    hits = search.keyword_search(conn, "What does E4711 mean?")
    assert [h.text for h in hits] == ["Error E4711: no paper."]


@pytest.mark.parametrize(
    "question", ["the of and", "a & | ! ( ' : *", "\x00", "it's 'odd'"]
)
def test_keyword_search_survives_any_question(conn, question):
    assert search.keyword_search(conn, question) == []


def test_deleting_a_document_deletes_its_passages(conn):
    conn.execute("DELETE FROM documents")
    assert conn.execute("SELECT count(*) FROM passages").fetchone()[0] == 0
