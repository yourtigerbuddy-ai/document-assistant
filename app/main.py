"""The web service and the page at http://localhost:8000"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import ollama
import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel, Field

from app import settings
from app.answer import answer
from app.search import client, search

log = logging.getLogger("uvicorn.error")
pool = ConnectionPool(settings.DATABASE_URL, open=False, timeout=5)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    pool.open()
    yield
    pool.close()


app = FastAPI(title="Document assistant", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class SourceOut(BaseModel):
    number: int
    heading: str
    url: str
    text: str


class AnswerOut(BaseModel):
    answer: str
    answered: bool  # false when the documents don't have the answer
    sources: list[SourceOut]


# These are plain `def` functions, so FastAPI runs each request in its own thread
# and a slow answer doesn't block the others.
@app.post("/ask")
def ask(body: Question) -> AnswerOut:
    with pool.connection() as conn:
        hits = search(conn, body.question)
    result = answer(body.question, hits)
    return AnswerOut(
        answer=result.text,
        answered=bool(result.sources),
        sources=[
            SourceOut(
                number=source.number,
                heading=source.passage.heading,
                url=source.passage.url,
                text=source.passage.text,
            )
            for source in result.sources
        ],
    )


@app.get("/health")
def health() -> dict[str, str | int]:
    client.show(settings.MODEL)
    client.show(settings.EMBED_MODEL)
    with pool.connection() as conn:
        count = conn.execute("SELECT count(*) FROM passages").fetchone()[0]
    return {"status": "ok", "passages": count}


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(Path(__file__).parent / "page.html")


# Lets a source link open your own files, such as /files/manual.pdf#page=3
app.mount("/files", StaticFiles(directory=settings.DOCUMENTS, check_dir=False))


# Turn failures into a message the caller can act on.
def problem(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


@app.exception_handler(psycopg.errors.UndefinedTable)
def no_documents(_: Request, error: Exception) -> JSONResponse:
    return problem(503, "No documents are loaded yet. Run: uv run ingest.py")


@app.exception_handler(PoolTimeout)
@app.exception_handler(psycopg.OperationalError)
def database_down(_: Request, error: Exception) -> JSONResponse:
    log.warning("database: %r", error)
    return problem(503, "Can't reach the database. Is it running?")


@app.exception_handler(httpx.TimeoutException)
def too_slow(_: Request, error: Exception) -> JSONResponse:
    return problem(504, "The model took too long to answer.")


@app.exception_handler(ollama.ResponseError)
def model_error(_: Request, error: ollama.ResponseError) -> JSONResponse:
    log.warning("ollama: %r", error)
    if error.status_code == 404:
        return problem(
            503,
            "Model not found. Run: "
            f"ollama pull {settings.MODEL} && ollama pull {settings.EMBED_MODEL}",
        )
    return problem(502, "The model returned an error.")


@app.exception_handler(ConnectionError)
@app.exception_handler(httpx.HTTPError)
def ollama_down(_: Request, error: Exception) -> JSONResponse:
    log.warning("ollama: %r", error)
    return problem(503, "Can't reach Ollama. Is it running?")
