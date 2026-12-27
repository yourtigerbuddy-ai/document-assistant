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

1. **Split:** each document becomes passages of up to 1,200 characters (`PASSAGE_CHARS`), cut at its headings.
2. **Store:** each passage is saved in PostgreSQL with its text and its embedding, a list of 1,024 numbers that stands for its meaning.
3. **Search:** a question is matched by meaning (pgvector) and by keyword, and the two lists are joined.
4. **Rerank:** a small model reads the question next to each of the best 20 passages and keeps 5.
5. **Answer:** the language model answers from those 5 passages and names them. An answer without a source is not accepted.

It declines in two places: before the model is asked, when no passage fits, and after, when the model finds no answer in the passages.

| Part | Default | Change it with |
| --- | --- | --- |
| Answers | `qwen3.5:4b` | `MODEL` |
| Rules for the answer | `app/prompts/default.txt` | `PROMPT` |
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

These check the code. They use a fake model, so they run without a GPU. The database tests are skipped when the database is off.

## Answer tests

These check the answers: does a change make the assistant better or worse? `evals/questions.jsonl` holds 50 questions about the FastAPI manual. 42 have a correct answer and the sentence that proves it. For the other 8, the right answer is "I don't know".

```bash
ollama pull ministral-3:8b                  # the second model, which scores the answers
uv run python -m evals.search               # how often is the right passage found?
uv run python -m evals.run first            # answer all 50 questions, save them as "first"
uv run python -m evals.judge first          # score them with the second model
uv run python -m evals.hand_check first     # score 20 yourself, to check the judge
```

Change one thing, run it under another name, and compare:

```bash
PROMPT=careful uv run python -m evals.run careful
uv run python -m evals.judge careful
uv run python -m evals.compare first careful
```

`MODEL=qwen3.5:2b` and `PASSAGE_CHARS=500` work the same way. Your own documents are not touched: the tests use their own tables.

A good answer is **correct** (it agrees with the known answer) and **supported** (the passages it names say everything it says).

How often the search puts the right passage in the top 5:

| Search | Passages up to 1,200 characters | Up to 500 |
| --- | --- | --- |
| By meaning | 38 of 42 | 37 of 42 |
| By keyword | 32 of 42 | 25 of 42 |
| Both, joined | 38 of 42 | 34 of 42 |
| Both, reranked | 41 of 42 | 42 of 42 |

How many of the 50 answers the judge called good, on an RTX 5060 Ti with 8 GB:

| Version | Good answers | Middle time per question |
| --- | --- | --- |
| `qwen3.5:4b`, default prompt | 46 | 1.8 s |
| `qwen3.5:4b`, careful prompt | 48 | 2.0 s |
| `qwen3.5:4b`, careful prompt, passages up to 500 | 44 | 1.2 s |
| `qwen3.5:2b`, careful prompt | 40 | 1.1 s |

The judge is not perfect. In a check by hand it agreed with a person on 15 of 20 answers, and many of its refusals are only about wording. So a small difference means nothing until you read the answers. The default stayed as it was, because no other version was clearly better.

### On every pull request

GitHub asks 10 of the questions with the real models, on a computer without a GPU. The check fails when the assistant invents an answer even once, or gets more than one other question wrong. To see it fail, open a pull request that copies `app/prompts/bad.txt` over `app/prompts/default.txt`.
