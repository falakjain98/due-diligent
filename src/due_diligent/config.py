"""Settings and screening thresholds. Edit numbers here, not in the code."""
import os

# storage
S3_BUCKET = "fin-fj"
INPUT_PREFIX = "input"
OUTPUT_PREFIX = "output"

# universe cleanup (main.py lines 27-28)
EXCLUDED_INDUSTRIES = ["Blank Checks"]

# filters (main.py lines 36, 46, 54, 62)
PE_MIN = 0
PE_MAX = 50
GROSS_MARGIN_MIN = 0.2
NET_MARGIN_MIN = 0.1
ROA_MIN = 0.05
ROE_MIN = 0.05

# rank buckets (main.py lines 126-129): (rank-1 cutoff, rank-2 cutoff)
ROA_RANK_CUTOFFS = (0.2, 0.1)              # higher is better
ROE_RANK_CUTOFFS = (0.2, 0.1)              # higher is better
DEBT_TO_EQUITY_RANK_CUTOFFS = (1, 2)       # lower is better
CAPEX_TO_INCOME_RANK_CUTOFFS = (0.25, 0.5) # lower is better

# where to read and write: "local" or "s3"
# An environment variable lets you switch without editing code: DD_STORAGE=s3 python -m due_diligent.cli
STORAGE_MODE = os.environ.get("DD_STORAGE", "local")

TICKERS_FILENAME = "sp500_tickers.csv"

# local mode
LOCAL_INPUT_DIR = "sample_data"
LOCAL_OUTPUT_DIR = "output"

# run controls
MAX_TICKERS = 10            # e.g. 10 while testing; None = all
PAUSE_BETWEEN_TICKERS = 0.3   # seconds, so yfinance doesn't throttle you

# API cache: how long a fetched company is reused before asking yfinance again
CACHE_TTL_SECONDS = 60 * 60   # 1 hour; prices move daily, statements quarterly

# LLM notes (week 4): which model each provider uses, and how much it thinks first
CLAUDE_MODEL = "claude-opus-5-5"
CLAUDE_EFFORT = "low"            # low | medium | high | xhigh | max
OPENAI_MODEL = "gpt-6-luna"
OPENAI_REASONING_EFFORT = "low"  # set to None if the model rejects a reasoning setting

# Dollars per 1M tokens as (input, output). Copied from each provider's pricing page on 11/25/2026.
PRICES_PER_MILLION = {
    "claude-opus-5-5": (4.00, 20.00),
    "gpt-6-luna": (0.1, 0.2),
    "text-embedding-3-small": (0.02, 0.0),   # embeddings: input only. Checked 12/2026; check again
}

EDGAR_CACHE_DIR = "data/edgar"   # git-ignored; every download is kept so reruns don't ask SEC again
EDGAR_PAUSE_SECONDS = 0.2        # wait before each real request: at most 5 a second (SEC's limit is 10)

# 10-K extraction: provider comparison picked the OpenAI model for cost
EXTRACT_MODEL = OPENAI_MODEL
EXTRACT_REASONING_EFFORT = "low"  # try "medium" only if the match rate is poor
XBRL_TOLERANCE = 0.01             # within 1% counts as a match (filings round to millions)

# Tool-calling assistant (week 6): same model as extraction, for the same cost reason
ASSISTANT_MODEL = OPENAI_MODEL
ASSISTANT_REASONING_EFFORT = "low"
ASSISTANT_MAX_ROUNDS = 5   # model calls per question; stops a confused model from looping forever

# Filings Q&A: chunk 10-K sections, embed them, search, answer with citations
EMBEDDING_MODEL = "text-embedding-3-small"  # same model as the week 4 embeddings experiment
RAG_INDEX_DIR = "data/rag"       # git-ignored, like data/edgar; delete it to rebuild from scratch
RAG_COLLECTION = "filings_150w"    # new name when chunking or the embedding model changes
CHUNK_MAX_WORDS = 150            # about 200 tokens: a paragraph or two
CHUNK_OVERLAP_WORDS = 30         # a new chunk repeats the previous chunk's last paragraph if it is this short
RAG_DEDUPE = True                # drop near-duplicate excerpts from the final top_k (week 8)
RAG_CANDIDATES = 20              # how many chunks each search (vector, keyword) returns before fusing
RAG_TOP_K = 5                    # chunks the answer model sees
RAG_HYBRID = True                # False = vector search only (for before/after comparisons)
RAG_RERANK = True                # False = skip the reranker (saves one model call per question)
QA_MODEL = OPENAI_MODEL          # answers and reranking, same cost reason as weeks 5 and 6
QA_REASONING_EFFORT = "low"

# Evaluating the filings Q&A
EVAL_QUESTIONS = "evals/filings_qa_questions.csv"  # the fixed question set; regenerate only on purpose
EVAL_RUNS_DIR = "evals/runs"     # one folder per run: results.csv (committed) + config.json
EVAL_NUMBER_TOLERANCE = 0.005    # an answer's number counts if within 0.5% of XBRL
JUDGE_MODEL = OPENAI_MODEL       # grades answers and citations; checked against your own grades first
JUDGE_REASONING_EFFORT = "medium"  # a judge should think a bit more than the system it grades
RAG_DEDUPE = False               # True = drop near-duplicate excerpts from the final top_k (change 2)
RAG_DEDUPE_OVERLAP = 0.5         # duplicates: half the smaller chunk's 8-word runs also appear in the other