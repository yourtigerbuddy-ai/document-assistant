"""The short test that runs on GitHub: 10 questions, no second model.

uv run python -m evals.check

It ends with an error, which turns the check on a pull request red, when
  - it invents an answer that the documents don't have, even once, or
  - more than one of the other answers is wrong.
"""

import sys

from evals.questions import connect, load_questions
from evals.run import ask_all

ALLOWED = 1  # small models are not perfect; one miss is not yet a bad change


def main() -> None:
    with connect() as conn:
        rows = ask_all(conn, load_questions(small=True))
    wrong = [row for row in rows if not row["key_words"]]
    for row in wrong:
        print(f"\nWRONG: {row['question']}")
        print(f"  It said: {row['answer']}")
        print(f"  Correct: {row['correct_answer'] or 'I do not know'}")
    print(f"\n{len(rows) - len(wrong)} of {len(rows)} right.")
    if any(row["correct_answer"] is None for row in wrong):
        sys.exit("FAILED: it invented an answer instead of saying I don't know.")
    if len(wrong) > ALLOWED:
        sys.exit(f"FAILED: more than {ALLOWED} wrong answer.")
    print("PASSED")


if __name__ == "__main__":
    main()
