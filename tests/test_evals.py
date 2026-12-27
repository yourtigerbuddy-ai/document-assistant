"""Tests for the answer tests themselves. They need no GPU and no database."""

import pytest

from app.search import Hit
from evals import check
from evals.compare import main as compare
from evals.hand_check import pick
from evals.judge import is_good
from evals.questions import Question, load_questions, proves
from evals.run import result_file, save_result, says_it


def row(id="a", correct_answer="Yes", declined=False, correct=True, supported=True):
    result = {
        "id": id,
        "question": "How?",
        "correct_answer": correct_answer,
        "found": True if correct_answer else None,
        "declined": declined,
        "answer": "Yes [1].",
        "key_words": True,
        "seconds": 1.0,
    }
    if correct_answer and not declined:
        verdict = {"reason": "", "correct": correct, "supported": supported}
        result["judge"] = verdict
    return result


def test_the_questions_are_complete():
    questions = load_questions()
    assert len(questions) == 50
    assert len({q.id for q in questions}) == 50
    for q in questions:
        has_proof = bool(q.document and q.proof and q.must_say)
        assert has_proof == (q.answer is not None), q.id
        # The key words must fit the correct answer, or no answer could pass.
        assert q.answer is None or says_it(q, q.answer), q.id


def test_the_short_test_has_both_kinds_of_question():
    small = load_questions(small=True)
    assert len(small) == 10
    assert sum(q.answer is None for q in small) == 3


def test_a_line_break_does_not_hide_the_proof():
    q = Question("a", "How?", "Yes", proof=["raise an exception"])
    assert proves(q, Hit(1, "", "", "First raise\nan  exception here.", 1.0))
    assert not proves(q, Hit(1, "", "", "Raise nothing.", 1.0))


@pytest.mark.parametrize(
    ("given", "good"),
    [
        (row(), True),
        (row(correct=False), False),
        (row(supported=False), False),
        (row(declined=True), False),
        (row(correct_answer=None, declined=True), True),
        (row(correct_answer=None, declined=False), False),
    ],
)
def test_what_counts_as_a_good_answer(given, good):
    assert is_good(given) is good


def test_the_hand_check_shows_refused_answers_too():
    rows = [row(str(n), correct=n > 5) for n in range(40)]
    chosen = pick(rows)
    assert len(chosen) == 20
    assert sum(not is_good(r) for r in chosen) == 6
    assert pick(rows) == chosen


class Database:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.mark.parametrize(
    ("wrong_answers", "invented", "passes"),
    [(0, 0, True), (1, 0, True), (2, 0, False), (0, 1, False)],
)
def test_when_the_github_check_fails(monkeypatch, wrong_answers, invented, passes):
    rows = [row() for _ in range(7)] + [row(correct_answer=None) for _ in range(3)]
    for r in rows[:wrong_answers] + rows[7 : 7 + invented]:
        r["key_words"] = False
    monkeypatch.setattr(check, "connect", Database)
    monkeypatch.setattr(check, "ask_all", lambda *_: rows)
    if passes:
        check.main()
    else:
        with pytest.raises(SystemExit, match="FAILED"):
            check.main()


def test_compare_names_what_changed(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("evals.run.RESULTS", tmp_path)
    info = {"model": "m", "prompt": "p", "passage_chars": 1200}
    for name, good in {"old": (False, True), "new": (True, True)}.items():
        rows = [row("x", correct=good[0]), row("y", correct=good[1])]
        save_result(name, {"settings": info, "judge_model": "j", "rows": rows})
    monkeypatch.setattr("sys.argv", ["compare", "old", "new"])
    compare()
    output = capsys.readouterr().out
    assert "fixed:  x" in output
    assert "can be luck" in output


def test_a_result_name_cannot_leave_the_folder():
    with pytest.raises(SystemExit):
        result_file("../secret")
