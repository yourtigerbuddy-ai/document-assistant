# Document assistant

Ask questions about your own documents. Every answer links to the passage it comes from, and when the documents don't have the answer, it says "I don't know". Everything runs on your computer.

## Run it

You need Docker and an NVIDIA GPU with 8 GB of memory.

```bash
docker compose up --build
```

The first start downloads about 4 GB of models and 40 pages of the [FastAPI manual](https://fastapi.tiangolo.com) to ask about. When you see `Uvicorn running`, open http://localhost:8000

No NVIDIA GPU? This version is slower but works:

```bash
docker compose -f compose.yaml -f compose.cpu.yaml up --build
```

## Use your own documents

Put `.md`, `.txt` or `.pdf` files in the `documents` folder, delete the ones you don't want, and start it again. Scanned PDFs don't work, because they hold pictures instead of text.

## How it works

1. **Split:** each document becomes passages of up to 1,200 characters, cut at its headings.
2. **Store:** each passage is saved in PostgreSQL with its text and its embedding, a list of 1,024 numbers that stands for its meaning.
3. **Search:** a question is matched by meaning (pgvector) and by keyword, and the two lists are joined.
4. **Rerank:** a small model reads the question next to each of the best 20 passages and keeps 5.
5. **Answer:** the language model answers from those 5 passages and names them. An answer without a source is not accepted.

It declines in two places: before the model is asked, when no passage fits, and after, when the model finds no answer in the passages.

| Part | Default | Change it with |
| --- | --- | --- |
| Answers | `qwen3.5:4b` | `MODEL` |
| Embeddings | `qwen3-embedding:0.6b` | `EMBED_MODEL`, and `EMBED_SIZE` in `app/settings.py` |
| Reranking | `Xenova/ms-marco-MiniLM-L-6-v2` (English only) | `RERANK_MODEL` |

## See the difference between the searches

With [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com) installed:

```bash
docker compose up -d db
uv run get_docs.py
uv run ingest.py
uv run compare.py "How do I return a 404?"
```

## Tests

```bash
uv run pytest
```

The tests use a fake model, so they run without a GPU. The database tests are skipped when the database is off.
