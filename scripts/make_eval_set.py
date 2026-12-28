"""Build the fixed eval question set: numeric questions from XBRL, plus your hand-written ones.

Numeric questions ("What were Apple's total revenues for fiscal year 2026?") get their answer
key from the XBRL facts filed with the same 10-K, the week 5 answer key. Revenue for every
filing, net income for the first --net-income filings. Hand-written questions come from
evals/hand_questions.csv. The result, evals/filings_qa_questions.csv, is committed: every
run uses the same questions, so runs can be compared.

Run from the repo root (SEC answers come from the EDGAR cache; no model calls, no cost):
    python scripts/make_eval_set.py
    python scripts/make_eval_set.py --net-income 20     # net income for all 20 companies
"""
from __future__ import annotations

import argparse

from due_diligent import config
from due_diligent.edgar import EdgarClient, read_filings
from due_diligent.evals import numeric_questions, read_questions, write_questions

FILINGS_CSV = "output/edgar/filings.csv"
HAND_QUESTIONS = "evals/hand_questions.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--net-income", type=int, default=10, help="how many filings get a net income question")
    parser.add_argument("--out", default=config.EVAL_QUESTIONS)
    args = parser.parse_args()

    client = EdgarClient()
    questions = []
    for n, filing in enumerate(read_filings(FILINGS_CSV)):
        fields = ["revenue"] + (["net_income"] if n < args.net_income else [])
        found = numeric_questions(filing, client.company_facts(filing.cik), fields)
        if len(found) < len(fields):
            print(f"  {filing.ticker}: XBRL had no answer for some of {fields}; skipped those")
        questions += found
    hand = read_questions(HAND_QUESTIONS)
    ids = [q.id for q in questions + hand]
    if len(ids) != len(set(ids)):
        raise SystemExit("Two questions share an id; ids must be unique.")
    write_questions(questions + hand, args.out)

    print(f"{len(questions)} numeric + {len(hand)} hand-written = {len(questions) + len(hand)} questions -> {args.out}\n")
    print("Check the answer key: open each company's MD&A and find these numbers (they're usually in millions).")
    for q in questions:
        print(f"  {q.id:<24} {q.answer_concept:<55} ${q.answer_value / 1e6:>12,.0f}M  FY{q.fiscal_year}")


if __name__ == "__main__":
    main()