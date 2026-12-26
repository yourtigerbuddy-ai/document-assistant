"""Step 1: load documents and split them into passages."""

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from pypdf import PdfReader

from app.settings import PASSAGE_CHARS

FILE_TYPES = {".md", ".txt", ".pdf"}


@dataclass
class Passage:
    heading: str  # where the text stands, such as "Query Parameters > Defaults"
    url: str  # opens the document at this place
    text: str


def load(path: Path, name: str) -> list[Passage]:
    """Read one document and return its passages. `name` is its path in the folder."""
    file_url = "/files/" + quote(name)
    if path.suffix.lower() == ".pdf":
        return load_pdf(path, file_url)
    return load_text(path.read_text(encoding="utf-8", errors="replace"), name, file_url)


def load_pdf(path: Path, file_url: str) -> list[Passage]:
    passages = []
    for number, page in enumerate(PdfReader(path).pages, start=1):
        # PostgreSQL can't store the NUL character, and some PDFs contain it.
        text = (page.extract_text() or "").replace("\x00", "")
        for piece in split(text):
            heading = f"{path.stem} > page {number}"
            passages.append(Passage(heading, f"{file_url}#page={number}", piece))
    return passages


def load_text(text: str, name: str, file_url: str) -> list[Passage]:
    """Split at Markdown headings first, so that no passage mixes two topics."""
    # get_docs.py writes the web address of each page into its first line.
    source = re.match(r"<!-- source: (\S+) -->\n", text)
    url = source[1] if source else file_url
    text = text[source.end() :] if source else text

    passages: list[Passage] = []
    path: list[str] = []  # the headings above the current line
    anchor = ""
    lines: list[str] = []
    fence = ""  # the marks that opened the current code block

    def finish_section() -> None:
        heading = " > ".join(filter(None, path)) or name
        link = url + (f"#{anchor}" if source and anchor else "")
        passages.extend(Passage(heading, link, p) for p in split("\n".join(lines)))
        lines.clear()

    for line in text.replace("\x00", "").splitlines():
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if mark and not fence:
            fence = mark[1]
        elif (
            mark and line.strip().startswith(fence) and not line.strip().strip(fence[0])
        ):
            fence = ""
        # A "#" inside a code block is a comment, not a heading.
        found = not fence and re.match(
            r"(#{1,6}) +(.+?)(?: *\{ *#([\w-]+) *\})?$", line
        )
        if not found:
            lines.append(line)
            continue
        finish_section()
        level = len(found[1])
        path = (path + [""] * level)[: level - 1] + [found[2].replace("`", "")]
        # The first heading is the page title, so it needs no jump mark.
        anchor = "" if level == 1 else found[3] or ""
    finish_section()
    return passages


def split(text: str) -> list[str]:
    """Pack whole paragraphs and code blocks into pieces of up to PASSAGE_CHARS."""
    # Cut at blank lines, but not at those inside a ``` code block.
    parts = re.split(r"(^```.*?^```[ \t]*$)", text, flags=re.DOTALL | re.MULTILINE)
    blocks = []
    for part in parts:
        blocks += [part] if part.startswith("```") else re.split(r"\n\s*\n", part)

    pieces: list[str] = []
    current = ""
    for block in blocks:
        for piece in cut(block.strip("\n")):
            if current and len(current) + len(piece) + 2 > PASSAGE_CHARS:
                pieces.append(current)
                # Repeat a short last paragraph, so a thought isn't cut in half.
                last = current.rsplit("\n\n", 1)[-1]
                fits = len(last) + len(piece) + 2 <= PASSAGE_CHARS
                current = (
                    last if len(last) <= 200 and "```" not in last and fits else ""
                )
            current = f"{current}\n\n{piece}" if current else piece
    pieces.append(current)
    return [piece.strip() for piece in pieces if piece.strip()]


def cut(block: str) -> list[str]:
    """Cut a block that is too long by itself, at line ends or between words."""
    pieces = [""]
    for line in block.splitlines(keepends=True):
        while len(line) > PASSAGE_CHARS:
            end = line.rfind(" ", 0, PASSAGE_CHARS) + 1 or PASSAGE_CHARS
            pieces.append(line[:end])
            line = line[end:]
        if len(pieces[-1]) + len(line) > PASSAGE_CHARS:
            pieces.append("")
        pieces[-1] += line
    return [piece.rstrip("\n") for piece in pieces if piece.strip()]
