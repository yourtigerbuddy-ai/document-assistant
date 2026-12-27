"""Test 3: a second model reads every answer and scores it.

uv run python -m evals.judge first
uv run python -m evals.judge first --again    after you changed the rules

It answers two questions, because an answer can fail in two ways:
  correct    does it say the same as the correct answer in questions.jsonl?
  supported  does everything it says stand in the passages it names?
"""

import json
import os
import sys
from typing import Literal

from pydantic import BaseModel

from app.search import client
from evals.questions import load_questions
from evals.run import load_result, save_result

# Another model family than the one that writes the answers, because a model tends
# to like its own mistakes.
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "ministral-3:8b")

CORRECT_RULES = """You compare an assistant's answer with the correct answer.

correct is true if the assistant's answer gives the main point of the correct answer. Other words, extra details and missing side details are fine. It is false if the answer contradicts the correct answer or misses its main point.

First write the reason in one short sentence."""

# The judge doesn't see the correct answer here. Otherwise it stops looking for
# mistakes as soon as the main point is right.
SUPPORTED_RULES = """You check facts. You get passages and an answer that was written from them.

Go through the answer sentence by sentence. For each sentence:
1. claim: copy the sentence.
2. passage_says: copy the words from the passages that come closest to it.
3. difference: say in one short sentence how the facts differ, or write "none".
4. verdict: choose one.
   - "same": the passages say this or it follows directly from them. Other words, a summary, a shortened example and left out details are all "same".
   - "wrong": the passages say something else, for example another number, name or range.
   - "stronger": the claim makes a strict rule of something that the passages only call possible or common.
   - "missing": no passage says anything like it.
When you are not sure, choose "same"."""


class Correct(BaseModel):
    reason: str  # first, so the model thinks before it decides
    correct: bool


class Claim(BaseModel):
    claim: str
    passage_says: str
    difference: str
    verdict: Literal["same", "wrong", "stronger", "missing"]


class Claims(BaseModel):
    claims: list[Claim]


def ask_judge[T: BaseModel](rules: str, text: str, shape: type[T]) -> T:
    response = client.chat(
        model=JUDGE_MODEL,
        messages=[
            {"role": "system", "content": rules},
            {"role": "user", "content": text},
        ],
        format=shape.model_json_schema(),  # the reply must have these fields
        options={"temperature": 0, "num_ctx": 8192, "num_predict": 1500},
    )
    return shape.model_validate_json(response.message.content or "")


def judge(row: dict) -> dict:
    main_point = ask_judge(
        CORRECT_RULES,
        f"Question: {row['question']}\n\nCorrect answer: {row['correct_answer']}\n\n"
        f"Assistant's answer: {row['answer']}",
        Correct,
    )
    passages = "\n\n".join(
        f"[{s['number']}] {s['heading']}\n{s['text']}" for s in row["sources"]
    )
    checked = ask_judge(
        SUPPORTED_RULES, f"Passages:\n\n{passages}\n\nAnswer: {row['answer']}", Claims
    )
    wrong = [c for c in checked.claims if c.verdict != "same"]
    reasons = [] if main_point.correct else [main_point.reason]
    reasons += [f"{c.claim!r} is {c.verdict}: {c.difference}" for c in wrong]
    return {
        "correct": main_point.correct,
        "supported": bool(checked.claims) and not wrong,
        "reason": " | ".join(reasons) or "No problem found.",
    }


def is_good(row: dict) -> bool:
    if row["correct_answer"] is None:
        return row["declined"]
    if row["declined"]:
        return False
    return row["judge"]["correct"] and row["judge"]["supported"]


def main() -> None:
    args = [arg for arg in sys.argv[1:] if arg != "--again"]
    if len(args) != 1:
        sys.exit(__doc__)
    name = args[0]
    result = load_result(name)
    rows = result["rows"]
    if "--again" in sys.argv:
        for row in rows:
            row.pop("judge", None)
    # Read again, so you can correct an answer without asking all questions again.
    answers = {q.id: q.answer for q in load_questions()}
    for number, row in enumerate(rows, start=1):
        row["correct_answer"] = answers.get(row["id"], row["correct_answer"])
        # "I don't know" needs no judge: it is right or wrong by itself.
        if row["correct_answer"] and not row["declined"] and "judge" not in row:
            row["judge"] = judge(row)
            save_result(name, result)  # after each one, so you can stop and go on
        print(
            f"{number:3}/{len(rows)} {'ok  ' if is_good(row) else 'FAIL'} {row['id']}",
            flush=True,
        )
    result["judge_model"] = JUDGE_MODEL
    save_result(name, result)

    for row in rows:
        if not is_good(row):
            print(f"\n{row['id']}: {row['question']}")
            print(f"  Answer:  {json.dumps(row['answer'], ensure_ascii=False)}")
            print(f"  Correct: {row['correct_answer'] or 'I do not know'}")
            if "judge" in row:
                print(f"  Judge:   {row['judge']['reason']}")
    print(f"\nGood answers: {sum(map(is_good, rows))} of {len(rows)}")


if __name__ == "__main__":
    main()
