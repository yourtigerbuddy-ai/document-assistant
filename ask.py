"""Ask one question in the terminal.

uv run ask.py "How do I return a 404?"
"""

import sys

import psycopg

from app import settings
from app.answer import answer
from app.search import search

question = " ".join(sys.argv[1:]) or "How do I return a 404?"

with psycopg.connect(settings.DATABASE_URL) as conn:
    hits = search(conn, question)
result = answer(question, hits)

print(result.text)
if result.sources:
    print("\nSources")
for source in result.sources:
    print(f"  [{source.number}] {source.passage.heading}\n      {source.passage.url}")
