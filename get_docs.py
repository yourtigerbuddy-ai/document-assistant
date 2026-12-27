"""Download 40 pages of the FastAPI manual as a first set of documents.

uv run get_docs.py

FastAPI's manual is free to use under the MIT license:
https://github.com/fastapi/fastapi/blob/master/LICENSE
"""

import re
import sys
from pathlib import Path

import httpx

from app.settings import DOCUMENTS

VERSION = "0.168.5"
RAW = f"https://raw.githubusercontent.com/fastapi/fastapi/{VERSION}"
SITE = "https://fastapi.tiangolo.com"
PAGES = """
async features
tutorial/first-steps tutorial/path-params tutorial/query-params tutorial/body
tutorial/query-params-str-validations tutorial/path-params-numeric-validations
tutorial/body-multiple-params tutorial/body-fields tutorial/body-nested-models
tutorial/extra-data-types tutorial/cookie-params tutorial/header-params
tutorial/response-model tutorial/extra-models tutorial/response-status-code
tutorial/request-forms tutorial/request-files tutorial/handling-errors
tutorial/path-operation-configuration tutorial/encoder tutorial/body-updates
tutorial/dependencies/index tutorial/dependencies/sub-dependencies
tutorial/dependencies/dependencies-with-yield
tutorial/security/first-steps tutorial/security/oauth2-jwt
tutorial/middleware tutorial/cors tutorial/sql-databases
tutorial/bigger-applications tutorial/background-tasks tutorial/metadata
tutorial/static-files tutorial/testing
advanced/websockets advanced/settings
deployment/https deployment/docker
""".split()  # noqa: SIM905


def get(client: httpx.Client, path: str) -> str:
    response = client.get(f"{RAW}/{path}")
    response.raise_for_status()
    return response.text


def add_code(client: httpx.Client, page: str) -> str:
    """The pages only point to their code examples, so put the code in."""
    seen = set()

    def code(match: re.Match[str]) -> str:
        path = match[1]
        if path in seen:  # a page often shows the same file several times
            return ""
        seen.add(path)
        return f"```python\n{get(client, path).strip()}\n```"

    return re.sub(r"\{\* (?:\.\./)+(\S+\.py)[^\n]*\*\}", code, page)


def download(folder: Path) -> None:
    if folder.is_dir() and any(p.is_file() for p in folder.rglob("[!.]*")):
        print(f"{folder}/ already has files, so nothing was downloaded.")
        return
    with httpx.Client(timeout=30, transport=httpx.HTTPTransport(retries=3)) as client:
        for number, page in enumerate(PAGES, start=1):
            text = add_code(client, get(client, f"docs/en/docs/{page}.md"))
            url = f"{SITE}/{page.removesuffix('index')}".rstrip("/") + "/"
            file = folder / f"{page.replace('/', '-')}.md"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f"<!-- source: {url} -->\n{text}", encoding="utf-8")
            print(f"\r{number} of {len(PAGES)} pages", end="", flush=True)
    print(f" saved in {folder}/")


if __name__ == "__main__":
    try:
        download(DOCUMENTS)
    except httpx.HTTPError as error:
        sys.exit(f"\nDownload failed: {error}")
