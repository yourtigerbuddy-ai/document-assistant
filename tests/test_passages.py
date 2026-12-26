from app.passages import load_text, split
from app.settings import PASSAGE_CHARS

PAGE = """<!-- source: https://example.com/errors/ -->
# Errors { #errors }

Intro.

## Use `HTTPException` { #use-httpexception }

Raise it.

```python
# not a heading

raise HTTPException(404)
```
"""


def test_a_passage_knows_its_headings_and_its_link():
    intro, use = load_text(PAGE, "errors.md", "/files/errors.md")
    assert (intro.heading, intro.url) == ("Errors", "https://example.com/errors/")
    assert use.heading == "Errors > Use HTTPException"
    assert use.url == "https://example.com/errors/#use-httpexception"
    assert "# not a heading\n\nraise HTTPException(404)" in use.text


def test_your_own_file_links_to_itself():
    [passage] = load_text("Just text.", "notes.txt", "/files/notes.txt")
    assert (passage.heading, passage.url) == ("notes.txt", "/files/notes.txt")


def test_no_passage_is_too_long_and_no_word_is_lost():
    words = [f"word{i}" for i in range(3000)]
    lines = "\n".join(" ".join(words[i : i + 9]) for i in range(0, 1500, 9))
    text = f"{lines}\n\n{' '.join(words[1500:])}\n\n```\n{lines}\n```"
    pieces = split(text)
    assert max(map(len, pieces)) <= PASSAGE_CHARS
    assert set(" ".join(pieces).split()) >= set(words)


def test_an_empty_section_makes_no_passage():
    assert (
        load_text("# Title\n\n## Next\n\nText.", "a.md", "/files/a.md")[0].text
        == "Text."
    )
