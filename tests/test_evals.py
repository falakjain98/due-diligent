"""Eval grading tests: answer keys from fake XBRL facts, number reading, retrieval checks, a fake judge."""
from types import SimpleNamespace

import pandas as pd

from due_diligent.edgar import Filing
from due_diligent.evals import (ClaimCheck, EvalQuestion, JudgeReply, LLMJudge, evidence_rank, grade_answer,
                                mentions_value, money_values, numeric_questions, rank_of, read_questions,
                                run_summary, short_name, support_share, write_questions)
from due_diligent.filings_qa import FilingAnswer, Source

FILING = Filing(ticker="AAPL", cik=320193, company="Apple Inc.", form="10-K", accession="acc-1",
                filing_date="2025-10-31", report_date="2025-09-27", document="aapl.htm")

def fact(val, end="2025-09-27", start="2024-09-29", accn="acc-1", fy=2025):
    return {"val": val, "end": end, "start": start, "accn": accn, "fy": fy}

FACTS = {"facts": {"us-gaap": {
    "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
        fact(391_035_000_000, end="2024-09-28", start="2023-10-01"),  # last year, same filing: ignored
        fact(416_161_000_000)]}},
    "NetIncomeLoss": {"units": {"USD": [fact(112_010_000_000)]}},
}}}

def answer(text, sources, **extra) -> FilingAnswer:
    fields = dict(question="q", text=text, sources=sources, invalid_citations=[], unsupported_numbers=[],
                  not_found=False, reranked=True, model="m", prompt_version="v1",
                  input_tokens=1000, output_tokens=100, latency_s=2.0)
    return FilingAnswer(**(fields | extra))

def source(n, chunk_id, text):
    return Source(number=n, chunk_id=chunk_id, citation="c", cited=True, text=text)

def test_short_name_drops_company_type_words():
    assert short_name("Apple Inc.") == "Apple"
    assert short_name("Meta Platforms, Inc.") == "Meta"
    assert short_name("NVIDIA Corporation") == "NVIDIA"
    assert short_name("Amazon.com, Inc.") == "Amazon.com"

def test_numeric_questions_use_this_filings_full_year_value():
    revenue, income = numeric_questions(FILING, FACTS, ["revenue", "net_income"])
    assert revenue.question == "What were Apple's total revenues for fiscal year 2025?"
    assert revenue.answer_value == 416_161_000_000 and revenue.fiscal_year == 2025
    assert income.answer_concept == "NetIncomeLoss" and income.id == "n-AAPL-net_income"

def test_numeric_questions_skip_fields_xbrl_lacks():
    facts = {"facts": {"us-gaap": {"NetIncomeLoss": FACTS["facts"]["us-gaap"]["NetIncomeLoss"]}}}
    assert [q.id for q in numeric_questions(FILING, facts, ["revenue", "net_income"])] == ["n-AAPL-net_income"]

def test_questions_round_trip_through_csv(tmp_path):
    questions = [EvalQuestion(id="n1", kind="numeric", question="Q?", ticker="AAPL", answer_value=1.5e9),
                 EvalQuestion(id="f09", kind="not_in_filings", question="Price?", expect="not_found")]
    write_questions(questions, tmp_path / "q.csv")
    assert read_questions(tmp_path / "q.csv") == questions

def test_money_values_reads_scale_words_and_ignores_citations():
    assert money_values("Net sales were $416.2 billion [2], up 6%.") == [(416.2e9, True), (6.0, False)]
    assert money_values("In 2025, sales were 1,234.") == [(1234.0, False)]   # year skipped, trailing "." dropped
    assert money_values("revenue of $1,234 million") == [(1234e6, True)]

def test_mentions_value_accepts_every_usual_way_of_writing_it():
    expected = 416_161_000_000
    for text in ["$416,161 million", "$416.2 billion", "$416.16 billion [1]", "Total net sales 416,161"]:
        assert mentions_value(text, expected), text
    assert not mentions_value("$391,035 million", expected)          # last year's number
    assert not mentions_value("$416 million", expected)               # right digits, wrong scale
    assert not mentions_value("up 6% in fiscal 2025", 6e6)            # small bare numbers never count
    assert not mentions_value("up 6% in fiscal 2025", 2025e6)         # nor bare years
    assert mentions_value("net income of 2,025", 2025e6)              # but 2,025 (in millions) does

def test_rank_of_handles_tickers_with_dashes_and_any_item():
    ids = ["AAPL-acc-7-001", "BRK-B-acc-1-004", "BRK-B-acc-7-000"]
    assert rank_of(ids, "BRK-B", "7") == 3
    assert rank_of(ids, "BRK-B") == 2
    assert rank_of(ids, "MSFT") is None

def test_evidence_rank_numeric_needs_the_value_in_the_right_company():
    q = EvalQuestion(id="n", kind="numeric", question="?", ticker="AAPL", answer_value=416_161e6)
    sources = [source(1, "MSFT-a-7-000", "Revenue was $416,161 million"),   # wrong company
               source(2, "AAPL-a-1-000", "Apple designs phones."),          # right company, no number
               source(3, "AAPL-a-7-002", "Total net sales were $416,161 million.")]
    assert evidence_rank(q, sources) == 3

def test_grade_numeric_answer_is_automatic():
    q = EvalQuestion(id="n", kind="numeric", question="?", ticker="AAPL", answer_value=416_161e6)
    sources = [source(1, "AAPL-a-7-002", "Total net sales were $416,161 million.")]
    right = grade_answer(q, answer("Apple's revenue was $416,161 million. [1]", sources))
    wrong = grade_answer(q, answer("Apple's revenue was $391,035 million. [1]", sources))
    assert right["correct"] == 1.0 and right["hit"] and right["evidence_rank"] == 1
    assert wrong["correct"] == 0.0 and wrong["hit"]   # search found it; the answer still got it wrong

def test_grade_not_found_and_judged_answers():
    nf = EvalQuestion(id="f09", kind="not_in_filings", question="?", expect="not_found")
    row = grade_answer(nf, answer("The filings I searched don't answer this.", [], not_found=True))
    assert row["correct"] == 1.0 and "hit" not in row
    written = EvalQuestion(id="f01", kind="risk", question="?", ticker="NVDA", item="1a")
    reply = JudgeReply(claims=[ClaimCheck(claim="a", cited=[1], supported="yes"),
                               ClaimCheck(claim="b", cited=[1], supported="partly")],
                       answer_grade="partly", reason="misses one risk")
    row = grade_answer(written, answer("x [1]", [source(1, "NVDA-a-1a-000", "x")]), reply)
    assert row["correct"] == 0.5 and row["citation_support"] == 0.75 and row["judge_grade"] == "partly"

def test_support_share_counts_partly_as_half():
    assert support_share(None) is None
    assert support_share(JudgeReply(claims=[], answer_grade="yes", reason="")) is None

def test_judge_sends_question_answer_and_excerpts():
    reply = JudgeReply(claims=[ClaimCheck(claim="c", cited=[1], supported="yes")], answer_grade="yes", reason="ok")
    seen = {}
    def parse(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(output_parsed=reply, usage=SimpleNamespace(input_tokens=500, output_tokens=50))
    client = SimpleNamespace(responses=SimpleNamespace(parse=parse))
    judge = LLMJudge(client=client, model="fake", reasoning_effort=None)
    assert judge.grade("What risks?", "Risk A. [1]", [source(1, "X-a-1a-000", "Risk A is real.")]) == reply
    assert "Risk A. [1]" in seen["input"] and 'excerpt number="1"' in seen["input"]
    assert judge.tokens_in == 500 and "reasoning" not in seen

def test_run_summary_rates_use_only_the_questions_they_apply_to():
    results = pd.DataFrame([
        {"id": "n1", "kind": "numeric", "expect": "answer", "hit": True, "keyword_rank": 3, "other_companies": 0,
         "correct": 1.0, "citation_support": 1.0},
        {"id": "n2", "kind": "numeric", "expect": "answer", "hit": False, "keyword_rank": None, "other_companies": 2,
         "correct": 0.0, "citation_support": 0.5},
        {"id": "f01", "kind": "risk", "expect": "answer", "hit": True, "keyword_rank": None, "other_companies": 0,
         "correct": 0.5, "citation_support": None},
        {"id": "f09", "kind": "not_in_filings", "expect": "not_found", "hit": None, "keyword_rank": None,
         "other_companies": None, "correct": 1.0, "citation_support": None},
    ]).assign(invalid_citations=0, unsupported_numbers=[0, 1, 0, 0], input_tokens=1_000_000,
              output_tokens=0, latency_s=[1, 2, 3, 4])
    summary = run_summary(results)
    assert summary["hit_rate"] == round(2 / 3, 3) and summary["keyword_hit_20"] == round(1 / 3, 3)
    assert summary["numeric_accuracy"] == 0.5 and summary["written_accuracy"] == 0.5
    assert summary["refusal_accuracy"] == 1.0 and summary["accuracy"] == 0.625
    assert summary["answers_with_unsupported_numbers"] == 1 and summary["median_latency_s"] == 2.5