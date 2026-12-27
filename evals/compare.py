"""Did a change make the assistant better or worse?

uv run python -m evals.compare first careful
"""

import sys

from evals.judge import is_good
from evals.run import load_result


def main() -> None:
    names = sys.argv[1:]
    if len(names) < 2:
        sys.exit(__doc__)
    results = {name: load_result(name) for name in names}
    for name, result in results.items():
        if "judge_model" not in result:
            sys.exit(f"Run this first: uv run python -m evals.judge {name}")

    width = max(16, *(len(name) + 2 for name in names))
    line = "{:22}" + f"{{:>{width}}}" * len(names)
    print(line.format("", *names))
    for key in ("model", "prompt", "passage_chars"):
        print(line.format(key, *(r["settings"][key] for r in results.values())))
    print()

    def count(label: str, test) -> None:
        cells = []
        for result in results.values():
            marks = [m for m in map(test, result["rows"]) if m is not None]
            cells.append(f"{sum(marks)} of {len(marks)}")
        print(line.format(label, *cells))

    def judged(key: str):
        return lambda row: row["judge"][key] if "judge" in row else None

    count("proof found", lambda row: row["found"])
    count("said the key words", lambda row: row["key_words"])
    count("judge: correct", judged("correct"))
    count("judge: supported", judged("supported"))
    count(
        "right to decline",
        lambda row: row["declined"] if row["correct_answer"] is None else None,
    )
    count("GOOD ANSWERS", is_good)
    seconds = [
        sorted(row["seconds"] for row in r["rows"])[len(r["rows"]) // 2]
        for r in results.values()
    ]
    print(line.format("seconds (middle)", *seconds))

    first, *others = names
    before = {row["id"]: is_good(row) for row in results[first]["rows"]}
    for name in others:
        after = {row["id"]: is_good(row) for row in results[name]["rows"]}
        fixed = [i for i in after if after[i] and not before.get(i, True)]
        broken = [i for i in after if not after[i] and before.get(i, False)]
        print(f"\nFrom {first} to {name}")
        print(f"  fixed:  {', '.join(fixed) or 'none'}")
        print(f"  broken: {', '.join(broken) or 'none'}")
        if abs(len(fixed) - len(broken)) < 3:
            print("  A difference of 1 or 2 can be luck. Don't call it better yet.")


if __name__ == "__main__":
    main()
