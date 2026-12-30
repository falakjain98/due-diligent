"""Ask one question about the indexed 10-Ks and see the answer, its sources and every search step.

Run from the repo root with your keys loaded:
    python scripts/ask_filings.py "What does NVIDIA say about export controls?"
    python scripts/ask_filings.py "What are the main risks?" --ticker AAPL
    python scripts/ask_filings.py "..." --no-rerank --no-hybrid   # to compare
    python scripts/ask_filings.py "..." --show-chunks             # print the excerpts the model saw
"""
from __future__ import annotations

import argparse

from due_diligent import config
from due_diligent.filings_qa import FilingsQA, answer_cost
from due_diligent.retrieval import FilingIndex, LLMReranker, OpenAIEmbedder, Retriever, open_collection


def build_qa(rerank: bool = config.RAG_RERANK, hybrid: bool = config.RAG_HYBRID,
             dedupe: bool = config.RAG_DEDUPE, top_k: int = config.RAG_TOP_K,
             collection: str = config.RAG_COLLECTION) -> FilingsQA:
    index = FilingIndex(open_collection(name=collection), OpenAIEmbedder())
    if index.count() == 0:
        raise SystemExit(f"The index {collection!r} is empty: run python scripts/build_index.py first.")
    retriever = Retriever(index, reranker=LLMReranker() if rerank else None, hybrid=hybrid,
                          dedupe=dedupe, top_k=top_k)
    return FilingsQA(retriever)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question")
    parser.add_argument("--ticker", action="append", help="only search this company (repeat for more)")
    parser.add_argument("--no-rerank", action="store_true")
    parser.add_argument("--no-hybrid", action="store_true")
    parser.add_argument("--show-chunks", action="store_true")
    args = parser.parse_args()

    qa = build_qa(rerank=not args.no_rerank, hybrid=not args.no_hybrid)
    answer = qa.ask(args.question, args.ticker)
    print("Vector top 5: ", answer.vector_ids[:5])
    print("Keyword top 5:", answer.keyword_ids[:5])
    print("Fused top 5:  ", answer.fused_ids[:5])
    print("Final:        ", [s.chunk_id for s in answer.sources], "(reranked)" if answer.reranked else "")

    print(f"\n{answer.text}\n")
    for source in answer.sources:
        print(f"  [{source.number}] {'*' if source.cited else ' '} {source.citation}  ({source.chunk_id})")
    print("  (* = cited)")
    if args.show_chunks:
        for source in answer.sources:
            print(f"\n--- [{source.number}] {source.citation}\n{source.text}")
    cost = answer_cost(answer)
    print(f"\nFlags: invalid citations {answer.invalid_citations or 'none'}, "
          f"unsupported numbers {answer.unsupported_numbers or 'none'}")
    print(f"{answer.input_tokens:,} in / {answer.output_tokens:,} out tokens, "
          f"{'$%.4f' % cost if cost is not None else 'no price'}, {answer.latency_s}s")
    print(answer.disclaimer)


if __name__ == "__main__":
    main()