"""Chunk the downloaded 10-Ks, embed the chunks and store them in the vector database.

Uses the filings that scripts/download_10ks.py listed in output/edgar/filings.csv (from the
EDGAR cache, so SEC isn't asked again). Chunks already in the index are skipped, so a
rerun after adding filings only pays for the new ones.

Run from the repo root with your keys loaded:
    set -a; source .env; set +a
    python scripts/build_index.py              # chunk, embed, store
    python scripts/build_index.py --dry-run    # chunk and count only: no API call, no cost
    python scripts/build_index.py --max-words 150 --collection filings_150w   # a second index (week 8)
"""
from __future__ import annotations

import argparse
import logging

import pandas as pd

from due_diligent import config
from due_diligent.chunking import RAG_ITEMS, chunk_filing
from due_diligent.edgar import EdgarClient, read_filings
from due_diligent.filings import filing_text

FILINGS_CSV = "output/edgar/filings.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="chunk and count only; don't embed")
    parser.add_argument("--max-words", type=int, default=config.CHUNK_MAX_WORDS)
    parser.add_argument("--overlap-words", type=int, default=config.CHUNK_OVERLAP_WORDS)
    parser.add_argument("--collection", default=config.RAG_COLLECTION,
                        help="a new name for each chunking setting, so indexes never mix")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    client = EdgarClient()
    filings = read_filings(FILINGS_CSV)
    all_chunks, rows = [], []
    for filing in filings:
        chunks = chunk_filing(filing, filing_text(client.filing_html(filing)),
                              max_words=args.max_words, overlap_words=args.overlap_words)
        all_chunks += chunks
        sizes = [len(c.text.split()) for c in chunks]
        rows.append({
            "ticker": filing.ticker,
            **{f"item_{item}": sum(c.item == item for c in chunks) for item in RAG_ITEMS},
            "chunks": len(chunks),
            "median_words": int(pd.Series(sizes).median()) if sizes else 0,
            "max_words": max(sizes, default=0),
        })
    print(pd.DataFrame(rows).to_string(index=False))
    words = sum(len(c.embed_text.split()) for c in all_chunks)
    print(f"\n{len(all_chunks)} chunks, about {words:,} words (~{int(words * 1.35):,} tokens)")

    if args.dry_run:
        return
    from due_diligent.retrieval import FilingIndex, OpenAIEmbedder, open_collection
    index = FilingIndex(open_collection(name=args.collection), OpenAIEmbedder())
    added = index.add(all_chunks)
    price = config.PRICES_PER_MILLION.get(config.EMBEDDING_MODEL, (0, 0))[0]
    tokens = index.embedder.tokens_used
    print(f"Added {added} new chunks ({tokens:,} tokens, ${tokens * price / 1e6:.4f}). "
          f"{args.collection!r} now holds {index.count()} chunks in {config.RAG_INDEX_DIR}/.")


if __name__ == "__main__":
    main()