"""Run the eval question set through the filings Q&A with one setup, grade it, and save the run.

Every run gets a name. It writes:
  evals/runs/<name>/results.csv    one graded row per question (small; commit it)
  evals/runs/<name>/config.json    the setup, prompt version and date, so a run is never a mystery
  output/evals/<name>/answers.jsonl  the full answers with their excerpts, and the judge's notes (git-ignored)

Run from the repo root with your keys loaded, after build_index.py and make_eval_set.py:
    python scripts/run_eval.py baseline                     # the config defaults: hybrid + rerank
    python scripts/run_eval.py baseline-norerank --no-rerank
    python scripts/run_eval.py dedupe --dedupe
    python scripts/run_eval.py chunks150 --collection filings_150w
    python scripts/run_eval.py try --limit 5 --no-judge      # a quick check that it all works
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from due_diligent import config
from due_diligent.evals import LLMJudge, grade_answer, read_questions, run_summary
from due_diligent.filings_qa import PROMPT_VERSION

from ask_filings import build_qa


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name", help="a short name for this run, e.g. baseline or tokenizer-fix")
    parser.add_argument("--no-rerank", action="store_true")
    parser.add_argument("--no-hybrid", action="store_true")
    parser.add_argument("--dedupe", action="store_true", help="drop near-duplicate excerpts (change 2)")
    parser.add_argument("--top-k", type=int, default=config.RAG_TOP_K)
    parser.add_argument("--collection", default=config.RAG_COLLECTION)
    parser.add_argument("--no-judge", action="store_true", help="skip the judge (written answers stay ungraded)")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--questions", default=config.EVAL_QUESTIONS)
    parser.add_argument("--force", action="store_true", help="overwrite a run with the same name")
    args = parser.parse_args()

    run_dir = Path(config.EVAL_RUNS_DIR) / args.name
    if (run_dir / "results.csv").exists() and not args.force:
        raise SystemExit(f"{run_dir} already exists. Pick a new name, or pass --force to overwrite it.")
    answers_dir = Path("output/evals") / args.name
    run_dir.mkdir(parents=True, exist_ok=True)
    answers_dir.mkdir(parents=True, exist_ok=True)

    setup = {
        "name": args.name, "started": datetime.now().isoformat(timespec="seconds"),
        "rerank": not args.no_rerank, "hybrid": not args.no_hybrid, "dedupe": args.dedupe,
        "top_k": args.top_k, "collection": args.collection, "candidates": config.RAG_CANDIDATES,
        "qa_model": config.QA_MODEL, "prompt_version": PROMPT_VERSION,
        "judge_model": None if args.no_judge else config.JUDGE_MODEL, "questions_file": args.questions,
    }
    qa = build_qa(rerank=setup["rerank"], hybrid=setup["hybrid"], dedupe=args.dedupe,
                  top_k=args.top_k, collection=args.collection)
    judge = None if args.no_judge else LLMJudge()
    questions = read_questions(args.questions)[:args.limit]

    rows = []
    with open(answers_dir / "answers.jsonl", "w") as answers_file:
        for n, question in enumerate(questions, start=1):
            answer = qa.ask(question.question)
            reply = judge.grade(question.question, answer.text, answer.sources) if judge else None
            row = grade_answer(question, answer, reply)
            rows.append(row)
            answers_file.write(json.dumps({
                "id": question.id, "answer": answer.model_dump(),
                "judge": reply.model_dump() if reply else None,
            }) + "\n")
            print(f"[{n}/{len(questions)}] {question.id:<22} hit={row.get('hit', '-')!s:<5} "
                  f"correct={row['correct']}  {answer.text[:70].replace(chr(10), ' ')}")

    results = pd.DataFrame(rows)
    results.to_csv(run_dir / "results.csv", index=False)
    summary = run_summary(results)
    if judge:
        price_in, price_out = config.PRICES_PER_MILLION.get(judge.model, (0, 0))
        summary["judge_cost_usd"] = round((judge.tokens_in * price_in + judge.tokens_out * price_out) / 1e6, 4)
    (run_dir / "config.json").write_text(json.dumps(setup | {"summary": summary}, indent=2) + "\n")

    print(f"\n{args.name}:")
    for key, value in summary.items():
        print(f"  {key:<34} {value}")
    print(f"\nSaved {run_dir}/results.csv and {answers_dir}/answers.jsonl")


if __name__ == "__main__":
    main()