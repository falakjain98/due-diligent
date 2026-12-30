"""Print a run's saved answers, one question at a time, for grading by hand.

Shows the question, the answer, each excerpt the model saw (cited ones marked *), and the
judge's verdict, from output/evals/<run>/answers.jsonl. No model calls.

    python scripts/show_answers.py baseline              # every question that isn't numeric
    python scripts/show_answers.py baseline f02 q15      # just these
    python scripts/show_answers.py baseline --all        # numeric ones too
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--all", action="store_true", help="include numeric questions")
    parser.add_argument("--short", action="store_true", help="first 300 characters of each excerpt")
    args = parser.parse_args()

    path = Path("output/evals") / args.run / "answers.jsonl"
    for line in path.read_text().splitlines():
        record = json.loads(line)
        qid, answer, judge = record["id"], record["answer"], record["judge"]
        if args.ids and qid not in args.ids:
            continue
        if not args.ids and not args.all and qid.startswith("n-"):
            continue
        print("=" * 100 + f"\n{qid}: {answer['question']}\n\n{answer['text']}\n")
        for source in answer["sources"]:
            text = source["text"][:300] + "..." if args.short else source["text"]
            print(f"--- [{source['number']}]{' *' if source['cited'] else ''} {source['citation']} ({source['chunk_id']})\n{text}\n")
        if judge:
            print(f"Judge: {judge['answer_grade']} - {judge['reason']}")
            for claim in judge["claims"]:
                print(f"  {claim['supported']:<7} {claim['cited']} {claim['claim'][:90]}")
        print()


if __name__ == "__main__":
    main()