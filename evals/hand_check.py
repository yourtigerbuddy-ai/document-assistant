"""Check the judge: you score 20 answers, then see how often it agreed with you.

uv run python -m evals.hand_check first

You don't see the judge's score until the end, so that it can't influence you.
"""

import random
import sys

from evals.judge import is_good
from evals.run import load_result, save_result

COUNT = 20


def pick(rows: list[dict]) -> list[dict]:
    """Take up to 10 answers the judge refused, and fill up with ones it accepted.

    With 20 random ones, there would be too few refused ones to learn from.
    """
    shuffled = random.Random(1).sample(rows, len(rows))  # the same pick every time
    judged = [row for row in shuffled if "judge" in row]
    refused = [row for row in judged if not is_good(row)][: COUNT // 2]
    accepted = [row for row in judged if is_good(row)]
    chosen = refused + accepted[: COUNT - len(refused)]
    return random.Random(2).sample(chosen, len(chosen))


def yes(question: str) -> bool:
    while True:
        reply = input(f"{question} (y/n) ").strip().lower()
        if reply in ("y", "n"):
            return reply == "y"


def report(rows: list[dict]) -> None:
    same = 0
    for row in rows:
        mine, judge = row["hand"], row["judge"]
        agree = all(mine[k] == judge[k] for k in ("correct", "supported"))
        same += agree
        if not agree:
            print(f"\n{row['id']}")
            for key in ("correct", "supported"):
                print(f"  {key:10} you: {mine[key]!s:6} judge: {judge[key]}")
            print(f"  Judge's reason: {judge['reason']}")
    print(f"\nThe judge agreed with you on {same} of {len(rows)} answers.")
    if same < 0.8 * len(rows):
        print("Below 80%: read the reasons above, then change RULES in evals/judge.py.")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    name = sys.argv[1]
    result = load_result(name)
    rows = pick(result["rows"])
    if not rows:
        sys.exit(f"Run this first: uv run python -m evals.judge {name}")

    print("Ctrl+C stops. Your scores are saved, and next time you go on from there.")
    try:
        for number, row in enumerate(rows, start=1):
            if "hand" in row:
                continue
            print(f"\n{'=' * 70}\n{number} of {len(rows)}: {row['question']}")
            print(f"\nCORRECT ANSWER\n{row['correct_answer']}")
            print(f"\nASSISTANT'S ANSWER\n{row['answer']}")
            for source in row["sources"]:
                print(f"\nPASSAGE [{source['number']}] {source['heading']}")
                print(source["text"])
            print()
            row["hand"] = {
                "correct": yes("Does it agree with the correct answer?"),
                "supported": yes("Do the passages say everything it says?"),
            }
            save_result(name, result)
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nSaved.")
    report(rows)


if __name__ == "__main__":
    main()
