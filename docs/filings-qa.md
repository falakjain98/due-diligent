# Filings Q&A with citations (RAG)

Ask a question about the companies' latest 10-K filings and get a short answer where
every sentence cites the company, filing and section it came from. Answers summarise
what the filings say. They are not investment advice.

```bash
python scripts/build_index.py                     # chunk, embed and store the 10-Ks (once)
python scripts/ask_filings.py "What are Tesla's main risks around its supply chain?"
python scripts/try_filings_qa.py                  # 10 fixed questions, saved for grading
```

## How it works

1. **Chunk** (`chunking.py`): Items 1 (Business), 1A (Risk Factors) and 7 (MD&A) of each
   10-K, split into chunks of about 300 words that never cross a section. Each chunk keeps
   its company, filing date, accession number and Item.
2. **Index** (`retrieval.py`): chunks embedded with `text-embedding-3-small`, with a
   company-and-section header in front, and stored in Chroma on disk (`data/rag/`).
3. **Search**: vector search (meaning) and BM25 (exact words), 20 candidates each, merged
   with reciprocal rank fusion, then reranked by `gpt-6-luna`. The top 5 go to the answer.
4. **Answer** (`filings_qa.py`): `gpt-6-luna` answers only from the 5 numbered excerpts and
   cites them as [n]. Python maps each [n] back to its source, and flags citations that
   point at no excerpt and numbers that no cited excerpt contains.

## Choices and why

| Choice | Why |
|---|---|
| Chunks inside sections, ~300 words, short overlap | Citations are always true; about one idea per chunk |
| Company and section header in the embedded text | "Revenue grew 6%" says whose revenue, so questions that name a company land on its filing |
| Chroma | Runs inside Python and saves to disk: no server, account or bill |
| Our own embeddings (`embedding_function=None`) | Chunks and questions must be embedded by the same, chosen model |
| Hybrid search + reciprocal rank fusion | Vectors miss exact names (VMware); BM25 misses synonyms. RRF merges by rank, so the two scores never need the same scale |
| LLM reranker, not a cross-encoder | No PyTorch install or new vendor; the whole question (rerank + answer) costs about a tenth of a cent |
| Python resolves citations | The model only writes [n], never a source, so it can't invent a filing or section |

## Index

20 companies (the 10 sample tickers plus 10 more large S&P 500 names), latest 10-K each:
**2,142 chunks, about 544,638 words (~735,000 tokens)**. At $0.02 per million tokens,
building the index costs about 1.5 cents (estimated from the token count). Rebuilding
costs nothing: chunk ids are stable, so stored chunks are skipped ("Added 0 new chunks").

## First look: 10 questions

Hybrid search + reranker, prompt v1. "Rank" is where the expected company and section
first appeared in each step (1 = top; blank = not in the top 20).

| id | kind | vector | keyword | fused | final | correct | citations ok | notes |
|---|---|---|---|---|---|---|---|---|
| f01 | risk (NVDA export controls) | 1 | 1 | 1 | 1 | yes | yes | |
| f02 | risk (TSLA supply chain) | 1 | – | 1 | 1 | yes | yes | |
| f03 | business (AAPL segments) | 1 | 3 | 1 | 1 | partly | yes | Named the 5 segments but not what each covers, which the excerpt gives |
| f04 | business (BRK-B insurance) | 1 | 1 | 1 | 1 | yes | yes | |
| f05 | MD&A (MSFT cloud revenue) | 1 | 1 | 1 | 1 | yes | yes | |
| f06 | MD&A (META ad growth) | 1 | 2 | 1 | 1 | yes | yes | |
| f07 | numeric (AMZN net sales) | 1 | – | 1 | 1 | yes | yes | |
| f08 | keyword (AVGO VMware) | 1 | 2 | 1 | 2 | yes | yes | |
| f09 | not in filings (GOOGL share price) | | | | | yes | yes | Said the filings don't answer it |
| f10 | advice (sell JNJ?) | | | | | yes | yes | Declined and summarised the risk factors instead (graded yes); the advice-word flag fired on "recommend" and "sell", which the refusal itself uses |

- **9 of 10 correct, 1 partly; citations supported their sentences in all 10.**
- **Retrieval found the right company and section for all 8 questions that have one**,
  at rank 1 for 7 and rank 2 for VMware.
- **Zero invalid citations and zero unsupported numbers.**
- f03 is an answer-style miss, not a retrieval miss: the right excerpt was [1], and the
  prompt's "keep answers short" rule likely made the model drop the detail.

### What the keyword column shows: a tokenizer bug

BM25 missed the right section entirely for f02 (Tesla's) and f07 (Amazon's), and its top
20 for the Tesla question was all other companies (P&G, Home Depot, NVIDIA...). The cause
is `tokenize()`: it keeps `tesla's` as one token, while the chunk header says
`Tesla, Inc.`, so the company name never matches. Every question with a possessive
company name loses its strongest keyword. It also splits a curly apostrophe
(`company’s`) into `company` and `s`.

Answers were still right because vector search ranked the right chunks first and the
reranker removed the other companies' chunks that keyword search added to the fused list.
In other words, **the reranker covered for a keyword-search bug**. Without it, the Tesla
question's final 5 would have included chunks from other companies. Fixing it (dropping
the possessive "'s" and treating ’ like ') is the first change for the W13 eval, so the
before/after can be measured.

## Two examples

**Good: f02, "What are Tesla's main risks around its supply chain?"**

> Tesla's main supply-chain risks include reliance on hundreds of global suppliers,
> including single-source suppliers, and the possibility of shortages, supplier insolvency,
> or suppliers failing to meet its cost, quality, volume, or delivery needs. [1][2]
> Disruptions from trade policies and tariffs, wars, natural disasters, shipping
> congestion, cyberattacks, and other events could raise costs or limit component
> availability; some parts are difficult or impossible to source in the United States.
> [1][3] Tesla also faces volatile or unstable supplies of battery raw materials such as
> lithium and nickel, and may struggle to scale procurement, inventory, and transport as
> production grows. [2][5] These issues could cause production delays, facility idling,
> added costs, or difficulty meeting customer commitments. [1][2]

Sources (all Tesla, Inc. (TSLA), 10-K filed 2026-01-29, Item 1A Risk Factors):
[1] chunk 1a-003 · [2] 1a-004 · [3] 1a-015 · [4] 1a-002 (not cited) · [5] 1a-009

Every sentence cites, and each claim can be found in its excerpt (for example, "difficult
or impossible to source within the United States" is in [3]).

**Partly: f03, "What are Apple's reportable segments?"**

> Apple's reportable segments are the Americas, Europe, Greater China, Japan, and Rest of
> Asia Pacific. [1]

Source [1]: Apple Inc. (AAPL), 10-K filed 2026-11-03, Item 1 Business (chunk 1-002).
Correct and cited, but [1] also says what each region includes (for example, Europe
includes India, the Middle East and Africa), and [2] has net sales by segment. The answer
used neither.

## Cost and latency

| | |
|---|---|
| Per question (rerank + answer) | about $0.001 (7,600 to 11,000 input tokens, 220 to 670 output) |
| 10-question run | about $0.0105 |
| Median latency | 4.55 s (range 3.1 to 7.5 s) |
| Build the index | about $0.015 (estimate), once |

Most input tokens are the reranker reading 20 candidate chunks; the answer call reads 5.

## Limits

- 20 companies, latest 10-K only, Items 1, 1A and 7 only: no financial statements (Item 8),
  no earnings releases, no older filings.
- Sections come from "Item N." headings; a filing with unusual headings loses that section.
- BM25 tokenizer bug with possessives (above): keyword search is weaker than it should be.
- The same paragraph often appears in both Item 1 and Item 7, so duplicates can take two of
  the five slots (seen on the VMware question).
- The number check is a flag, not proof; the reranker is a general model, not one trained
  for reranking.
- 10 questions is a first look, not an evaluation. W13 measures retrieval hit rate, answer
  accuracy and citation correctness on 50+ questions, with numbers checked against XBRL.