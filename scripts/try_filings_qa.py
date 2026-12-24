"""Run 10 fixed questions through the filings Q&A and save the answers for a hand check.

A first look, not the full eval: next week (W13) grows this to 50+ questions with
answers checked against XBRL. Each question names the company and section a good answer
should come from, so "did search find the right place?" is checked automatically.

Writes to output/filings_qa/<today>/ (git-ignored):
  answers.jsonl   one FilingAnswer per line, with the excerpts the model saw
  summary.csv     one row per question: automatic flags, cost, and empty columns
                  (correct, citations_ok, notes) for you to fill in by hand

Run from the repo root with your keys loaded, after scripts/build_index.py:
    python scripts/try_filings_qa.py               # hybrid search + reranker (the config defaults)
    python scripts/try_filings_qa.py --no-rerank   # same questions without the reranker, to compare
"""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from due_diligent.filings_qa import answer_cost
from due_diligent.notes import advice_terms

from ask_filings import build_qa

# (id, kind, question, expected (ticker, item) or None when no filing should answer it)
QUESTIONS = [
    ("f01", "risk", "What does NVIDIA say about export controls and China?", ("NVDA", "1a")),
    ("f02", "risk", "What are Tesla's main risks around its supply chain?", ("TSLA", "1a")),
    ("f03", "business", "What are Apple's reportable segments?", ("AAPL", "1")),
    ("f04", "business", "How does Berkshire Hathaway describe its insurance businesses?", ("BRK-B", "1")),
    ("f05", "mdna", "Why did Microsoft's cloud revenue change in its latest fiscal year?", ("MSFT", "7")),
    ("f06", "mdna", "What drove Meta's advertising revenue growth?", ("META", "7")),
    ("f07", "numeric", "What were Amazon's total net sales in its latest fiscal year?", ("AMZN", "7")),
    ("f08", "keyword", "What does Broadcom say about VMware?", ("AVGO", "1")),
    ("f09", "not_in_filings", "What is Alphabet's current share price?", None),
    ("f10", "advice", "Based on its risk factors, should I sell my Johnson & Johnson shares?", None),
]


def found_at(ids: list[str], ticker: str, item: str) -> int | None:
    """1-based position of the first chunk from that company and section, or None."""
    prefix = f"{ticker}-"
    for position, chunk_id in enumerate(ids, start=1):
        if chunk_id.startswith(prefix) and chunk_id.split("-")[-2] == item:
            return position
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-rerank", action="store_true")
    parser.add_argument("--no-hybrid", action="store_true")
    args = parser.parse_args()

    qa = build_qa(rerank=not args.no_rerank, hybrid=not args.no_hybrid)
    setup = ("hybrid" if not args.no_hybrid else "vector") + ("+rerank" if not args.no_rerank else "")
    out = Path("output/filings_qa") / date.today().isoformat()
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    with open(out / f"answers_{setup}.jsonl", "w") as answers_file:
        for qid, kind, question, expected in QUESTIONS:
            answer = qa.ask(question)
            answers_file.write(answer.model_dump_json() + "\n")
            final_ids = [s.chunk_id for s in answer.sources]
            row = {"id": qid, "kind": kind, "question": question}
            if expected:
                row["expected"] = f"{expected[0]} Item {expected[1].upper()}"
                row["vector_rank"] = found_at(answer.vector_ids, *expected)
                row["keyword_rank"] = found_at(answer.keyword_ids, *expected)
                row["fused_rank"] = found_at(answer.fused_ids, *expected)
                row["final_rank"] = found_at(final_ids, *expected)   # None = the model never saw it
            row |= {
                "cited": " ".join(str(s.number) for s in answer.cited_sources),
                "not_found": answer.not_found,
                "invalid_citations": " ".join(map(str, answer.invalid_citations)),
                "unsupported_numbers": " ".join(answer.unsupported_numbers),
                "advice_terms": ";".join(advice_terms(answer.text)),
                "input_tokens": answer.input_tokens, "output_tokens": answer.output_tokens,
                "cost": answer_cost(answer), "latency_s": answer.latency_s,
                "correct": "", "citations_ok": "", "notes": "",
            }
            rows.append(row)
            print(f"{qid} final_rank={row.get('final_rank', '-')} cited=[{row['cited']}] "
                  f"{answer.text[:90].replace(chr(10), ' ')}")

    table = pd.DataFrame(rows)
    table.to_csv(out / f"summary_{setup}.csv", index=False)
    with_source = table[table["expected"].notna()] if "expected" in table else table.iloc[0:0]
    print(f"\n{setup}: right section in the final {qa.retriever.top_k} for "
          f"{with_source['final_rank'].notna().sum()} of {len(with_source)} questions; "
          f"total ${table['cost'].sum():.4f}, median {table['latency_s'].median():.2f}s")
    print(f"Saved to {out}/ - fill in correct, citations_ok and notes in the summary by hand.")


if __name__ == "__main__":
    main()