"""All settings in one place. Each one can be changed with an environment variable."""

import os
from pathlib import Path

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"
)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
DOCUMENTS = Path(os.getenv("DOCUMENTS", "documents"))
MODEL_CACHE = os.getenv(
    "MODEL_CACHE", str(Path.home() / ".cache" / "document-assistant")
)

MODEL = os.getenv("MODEL", "qwen3.5:4b")  # writes the answers
PROMPT = os.getenv("PROMPT", "default")  # a file in app/prompts
EMBED_MODEL = os.getenv("EMBED_MODEL", "qwen3-embedding:0.6b")  # text to numbers
EMBED_SIZE = 1024  # how many numbers EMBED_MODEL returns for each passage
RERANK_MODEL = os.getenv("RERANK_MODEL", "Xenova/ms-marco-MiniLM-L-6-v2")

PASSAGE_CHARS = int(os.getenv("PASSAGE_CHARS", "1200"))  # longest passage
CANDIDATES = 20  # how many passages each search method may suggest
TOP = 5  # how many passages the model gets to read
# Below this rerank score, no passage fits and the assistant declines.
MIN_SCORE = float(os.getenv("MIN_SCORE", "-6"))
