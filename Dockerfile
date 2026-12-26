FROM python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir uv
# Install packages first: Docker reuses this layer until the lock file changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
ENV PATH="/srv/.venv/bin:$PATH"
COPY app ./app
COPY get_docs.py ingest.py ./
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
