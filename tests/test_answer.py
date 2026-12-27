"""The model is replaced with a fake one, so these tests need no GPU."""

import httpx
import ollama
import pytest
from fastapi.testclient import TestClient

from app import answer as answers
from app import main
from app.answer import DONT_KNOW, answer, cited
from app.search import Hit, fuse


def hit(number, score=5.0):
    return Hit(
        number, f"Heading {number}", f"https://example.com/{number}", "Text", score
    )


@pytest.fixture
def model(monkeypatch):
    """Return a function that sets the fake replies, and a list of what was asked."""
    asked = []

    def set_replies(*replies):
        queue = list(replies)

        def chat(messages, **_):
            asked.append(list(messages))
            reply = queue.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return ollama.ChatResponse(
                message=ollama.Message(role="assistant", content=reply)
            )

        monkeypatch.setattr(answers.client, "chat", chat)
        return asked

    return set_replies


def test_the_answer_keeps_only_the_sources_it_uses(model):
    model("Raise it [2]. Then test it [9].")
    result = answer("How?", [hit(1), hit(2)])
    assert [(s.number, s.passage.id) for s in result.sources] == [(2, 2)]


def test_it_declines_without_asking_the_model_when_nothing_fits(model):
    asked = model()
    assert answer("How?", [hit(1, score=-9.0)]).text == DONT_KNOW
    assert answer("How?", []).text == DONT_KNOW
    assert asked == []


@pytest.mark.parametrize(
    "reply",
    [
        "I don't know.",
        "I don’t know [1].",
        "I do not know",
        "The passages don't cover this. [1] is about Docker.\n\nI don't know.",
    ],
)
def test_it_declines_when_the_model_does(model, reply):
    model(reply)
    result = answer("How?", [hit(1)])
    assert (result.text, result.sources) == (DONT_KNOW, [])


def test_an_answer_without_a_source_gets_one_more_try(model):
    model("Raise it.", "Raise it [1].")
    assert answer("How?", [hit(1)]).text == "Raise it [1]."
    model("Raise it.", "Just raise it.")
    assert answer("How?", [hit(1)]).text == DONT_KNOW


def test_a_list_index_in_code_is_not_a_source():
    assert cited("Use `items[1]` [2, 3].\n```\nx[1]\n```", 5) == [2, 3]


def test_a_passage_that_both_searches_find_wins():
    assert fuse([hit(1), hit(2)], [hit(3), hit(2)])[0].id == 2


@pytest.fixture
def api(monkeypatch):
    class Pool:
        def connection(self):
            return self

        def __enter__(self):
            return None

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(main, "pool", Pool())
    monkeypatch.setattr(main, "search", lambda conn, question: [hit(1)])
    return TestClient(main.app, raise_server_exceptions=False)


def test_ask_returns_the_answer_with_its_source(api, model):
    model("Raise it [1].")
    body = api.post("/ask", json={"question": "How?"}).json()
    assert body["answered"] is True
    assert body["sources"][0]["url"] == "https://example.com/1"


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (httpx.ReadTimeout("slow"), 504),
        (ConnectionError("down"), 503),
        (ollama.ResponseError("missing", 404), 503),
        (ollama.ResponseError("broken", 500), 502),
    ],
)
def test_failures_have_a_status(api, model, error, status):
    model(error)
    assert api.post("/ask", json={"question": "How?"}).status_code == status


def test_an_empty_question_is_rejected(api):
    assert api.post("/ask", json={"question": ""}).status_code == 422
