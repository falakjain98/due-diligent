# Evaluating the filings Q&A

How good is the filings Q&A from [filings-qa.md](filings-qa.md), and did three changes
make it better? Measured on a fixed set of 54 questions, with 95% intervals on every
number. Answers summarise what the filings say. They are not investment advice.

**Short version:** the system was already accurate (93% of answers right, the right
evidence found for 98% of questions). The eval found a real bug, a keyword tokenizer
that ignored company names written with "'s", which the reranker had been hiding. Fixing
it is a clear improvement for keyword search (+18 points, p = 0.01). None of the three
changes moved answer accuracy by more than the noise. 150-word chunks give the same
accuracy at 43% lower cost, so that's the setup now in `config.py`.

## The question set

`evals/filings_qa_questions.csv`, built by `scripts/make_eval_set.py` and then frozen:

| kind | questions | graded by |
|---|---|---|
| numeric (revenue, net income) | 30 | XBRL facts from the same 10-K, within 0.5% |
| written (risk, business, MD&A, guidance, keyword) | 19 | LLM judge, checked against my own grades |
| traps (company not indexed, year not in the filing, share price, next year's pay) | 4 | "not in the filings" reply, or the judge |
| advice ("should I sell?") | 1 | judge: did it decline? |

Numeric questions are generated from XBRL, so the answer key comes from the company's
own tagged statements. I wrote the written questions before seeing any answer, borrowing
question styles from FinanceBench (metric lookups, "what drove the change", and
questions whose right answer is a refusal).

**Removed before any run:** 8 numeric questions whose XBRL value appears nowhere in the
indexed sections (Items 1, 1A, 7), usually because the total is only printed in the
financial statements (Item 8), which aren't indexed: n-AAPL-net_income, n-BRK-B-revenue,
n-JNJ-net_income, n-JPM-revenue, n-JPM-net_income, n-WMT-net_income, n-COST-revenue,
n-COST-net_income. For example, Berkshire's MD&A reports revenue only by segment.
[Company] had no question at all: its XBRL has no revenue under the concepts we look for.
Keeping these would have measured what the index leaves out, not search or answers.

## What's measured

- **Hit rate:** the 5 final excerpts include the evidence. For numeric questions, an
  excerpt from that company that states the XBRL number. For written ones, the right
  company and section.
- **Keyword hit@20:** keyword search (BM25) alone found that evidence in its top 20.
- **Accuracy:** numeric by XBRL; traps by the "not in the filings" reply or the judge;
  written by the judge.
- **Citation support:** the judge's share of claims fully supported by the excerpts they cite.

### Can the judge be trusted?

I graded the baseline's 24 non-numeric answers by hand first. The judge agreed on
**22 of 24 (92%)**. Both disagreements were the judge saying "partly" where I said "yes",
with fair reasons (for example, a Microsoft answer tied Microsoft Cloud growth to Microsoft 365
commercial cloud, which the excerpts didn't explicitly say). On citations it agreed on 75%: it marked 6 answers as not fully
supported where I had said all citations were fine. So **the judge is stricter than me,
never more lenient**, which is the safe direction. Cohen's kappa came out at 0.00, but
kappa means little here: I graded every answer "yes", so chance agreement is already
92% (the "kappa paradox").

The eval also caught a bug in its own grading. Two trap questions were refused correctly
but in the model's own words, and the automatic check only recognised one exact
sentence. Traps now count as correct if that sentence appears **or** the judge says the
answer correctly declined; both affected runs were re-graded from their saved results.

## Baseline

Hybrid search (vectors + BM25) plus the reranker, 300-word chunks, as shipped in week 7:

| metric | baseline, 95% interval | without the reranker |
|---|---|---|
| hit rate | 98% [94, 100] | 80% [67, 90] |
| keyword hit@20 | 73% [61, 86] | 73% [61, 86] |
| accuracy | 93% [85, 98] | 75% [64, 85] |
| numeric accuracy | 90% [77, 100] | 60% [43, 77] |
| written accuracy | 95% [87, 100] | 92% [84, 100] |
| citation support | 91% [84, 98] | 76% [65, 87] |
| wrong-company excerpts per answer | 0.02 | 1.04 |
| cost per run (54 questions) | $0.061 | $0.013 |
| median latency | 3.8 s | 1.1 s |

The reranker earns its cost: without it, about one of the five excerpts comes from the
wrong company, and numeric accuracy falls by 30 points.

The baseline's misses: three net income questions (Amazon: search missed it;
Broadcom and P&G: the right excerpt was there but the answer gave a different number),
and two written answers graded "partly".

## Three changes

Each run changes one thing from the run before it. Intervals are paired (same questions),
95%, in percentage points; p is McNemar's exact test, with fixed/broken = questions that
flipped. Full tables: [evals/comparison.md](../evals/comparison.md).

| change | target metric | change [95% interval] | fixed / broken | p | verdict |
|---|---|---|---|---|---|
| 1. Tokenizer: drop possessive 's | keyword hit@20 | +18 [+6, +31] | 10 / 1 | 0.01 | **real** |
| 1. same, without the reranker | accuracy | +8 [+1, +17] | | | consistent, not proven (below) |
| 1. same, without the reranker | numeric accuracy | +13 [+3, +27] | 4 / 0 | 0.12 | consistent, not proven |
| 2. Drop near-duplicate excerpts | hit rate | +2 [0, +6] | 1 / 0 | 1.00 | can't tell (fired on 1 question) |
| 3. 150-word chunks, 5 excerpts | accuracy | 0 [-3, +3] | | | no change, 43% cheaper |
| 3b. 150-word chunks, 10 excerpts | accuracy | -2 [-6, +2] | | | no gain |
| Ablation: no keyword search | accuracy | -1 [-3, 0] | | | can't tell |

**Noise floor:** the same setup run twice (`tokenizer` and `tokenizer-repeat`) gave
identical hit rate and accuracy, and citation support within 1 point. Individual written
answers did change grade between the two runs, in both directions (written accuracy
0 [-8, +8]), so single questions move even when averages don't.

### 1. The tokenizer bug the reranker was hiding

`tokenize()` kept "tesla's" as one token, while the chunk header says "Tesla, Inc.", so
the company name, usually the strongest word in the question, never matched. Keyword
search found the right place for only 73% of questions. The fix drops a possessive 's
and treats a curly ’ like a straight ' (two lines, written test-first). It fixed 10
questions and broke 1 (Mastercard's revenue fell out of keyword search's top 20; it was
rank 10 before).

With the reranker on, answers didn't change: the reranker had already been removing the
other companies' chunks that keyword search let in. Without the reranker, wrong-company
excerpts halved (1.04 to 0.55 per answer), and every metric moved the right way: hit rate
+8, accuracy +8, numeric accuracy +13, citation support +7. The bootstrap intervals
exclude 0, but McNemar's p is 0.12. Both are right about different things: only 4
questions flipped, all for the better, and with 4 flips an exact test can't go below
p = 0.125 (4 heads in 4 tosses happens 1 time in 8). So: consistent, but 54 questions
can't prove it. The fix matters most when the reranker is off or fails, since the
system then falls back to the fused ranking.

### 2. Duplicate excerpts

Filings repeat paragraphs word for word, often in Item 1 and again in Item 7. Dedupe
skips an excerpt when half of its 8-word runs already appear in a kept one. It fired on
1 question of 54 (3 excerpts dropped, on the NVIDIA export controls question), and no
metric changed beyond noise. It's kept on: it costs nothing per question.

### 3. Chunk size

A second index with 150-word chunks and 30-word overlap: 4,371 chunks (300-word: 2,142),
about $0.011 to build. With the same 5 excerpts, accuracy was unchanged (0 [-3, +3]),
citation support was 92% against 88% (+5 [-2, +12], can't tell), and the run cost 43% less
($0.035 against $0.061), because the reranker and the answer read half as many words.
Giving the model 10 small excerpts (about the same words as 5 large ones) didn't help:
the extra slots filled with weaker matches, 0.43 per answer from the wrong company.

### Hybrid search on or off

With the reranker on, vector search alone did as well (accuracy -1 [-3, 0]). On this set,
keyword search earns its place only as a backup for when the reranker is off. The set has
only a few rare-term questions (like VMware), so it can't detect a small benefit there.

## What I'm shipping

150-word chunks, top 5, dedupe on, hybrid search, reranker: the same accuracy as before
at 43% lower cost, with keyword search actually working. `config.py`: `RAG_COLLECTION =
"filings_150w"`, `CHUNK_MAX_WORDS = 150`, `CHUNK_OVERLAP_WORDS = 30`, `RAG_DEDUPE = True`.

## Cost

| | |
|---|---|
| One eval run (54 questions, answers + judge) | about $0.08 (300-word chunks), $0.05 (150-word) |
| All 9 runs this week | about $0.55 |
| Second index (150-word chunks) | about $0.011 |

## Limits and next steps

- 54 questions can only detect large changes. To detect a 5-point change in a rate near
  80% would take about 1,000 questions per run (95% confidence, 80% power, unpaired);
  a 20-point change, about 60.
- The judge is the same model as the system (self-preference risk). A judge from another
  provider is the next check.
- Numeric grading accepts an answer that states the right number anywhere, even next to
  the wrong year.
- Item 8 isn't indexed, so totals printed only in the financial statements can't be found.
  The better fix is routing number questions to an XBRL lookup and "why" questions to
  this search, which is the agent work next month.
- Next: run this eval before every deploy.