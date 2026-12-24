"""Filings Q&A tests: a fake retriever and a fake model, so no network."""
from types import SimpleNamespace

from due_diligent.filings_qa import NOT_FOUND, FilingsQA, cited_numbers, excerpts_block, unsupported_numbers
from due_diligent.retrieval import Retrieval
from test_retrieval import CHUNKS, chunk

SALES = chunk("AAPL", "7", 1, "Total net sales were $416,161 million, up 6% from last year.")

class FakeRetriever:
    def __init__(self, chunks, reranker=None):
        self.chunks = chunks
        self.reranker = reranker
        self.asked = []
    def search(self, question, tickers=None):
        self.asked.append((question, tickers))
        return Retrieval(question=question, chunks=self.chunks, reranked=self.reranker is not None)

class FakeModel:
    def __init__(self, text):
        self.text = text
        self.responses = self
        self.sent = []
    def create(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(output_text=self.text, usage=SimpleNamespace(input_tokens=1000, output_tokens=50))

def test_excerpts_are_numbered_with_their_citation():
    block = excerpts_block([SALES])
    assert block.startswith('<excerpt number="1" source="AAPL Corp (AAPL), 10-K filed 2025-10-31, Item 7 ')
    assert "$416,161 million" in block

def test_cited_numbers_in_first_use_order():
    assert cited_numbers("A [2]. B [1][2]. C [3].") == [2, 1, 3]

def test_numbers_must_appear_in_a_cited_excerpt():
    assert unsupported_numbers("Sales were $416,161 million [1], up 6% [1].", [SALES]) == []
    assert unsupported_numbers("Sales were $420,000 million [1].", [SALES]) == ["420,000"]

def test_answer_marks_cited_sources_and_sends_the_excerpts():
    model = FakeModel("Net sales were $416,161 million [2].")
    answer = FilingsQA(FakeRetriever([CHUNKS[0], SALES]), client=model).ask("What were Apple's sales?")
    assert [s.cited for s in answer.sources] == [False, True]
    assert answer.cited_sources[0].citation.endswith("Item 7 Management's Discussion and Analysis")
    assert answer.invalid_citations == [] and answer.unsupported_numbers == [] and not answer.not_found
    assert "Question: What were Apple's sales?" in model.sent[0]["input"]
    assert '<excerpt number="2"' in model.sent[0]["input"]

def test_made_up_citation_is_flagged():
    answer = FilingsQA(FakeRetriever([SALES]), client=FakeModel("Sales grew [1][4].")).ask("q")
    assert answer.invalid_citations == [4]

def test_not_found_answer_is_recognised():
    answer = FilingsQA(FakeRetriever([SALES]), client=FakeModel(NOT_FOUND)).ask("Who is the CEO's dog?")
    assert answer.not_found and answer.cited_sources == []

def test_no_chunks_means_no_model_call():
    model = FakeModel("should not be used")
    answer = FilingsQA(FakeRetriever([]), client=model).ask("q", tickers=["ZZZZ"])
    assert answer.text == NOT_FOUND and model.sent == []

def test_reranker_tokens_are_added_to_the_answer():
    reranker = SimpleNamespace(tokens_in=0, tokens_out=0)
    retriever = FakeRetriever([SALES], reranker=reranker)
    def search(question, tickers=None):  # a reranker call during search
        reranker.tokens_in += 400
        reranker.tokens_out += 20
        return Retrieval(question=question, chunks=[SALES], reranked=True)
    retriever.search = search
    answer = FilingsQA(retriever, client=FakeModel("Sales [1].")).ask("q")
    assert answer.input_tokens == 1400 and answer.output_tokens == 70 and answer.reranked
def test_disclaimer_is_about_filings():
    answer = FilingsQA(FakeRetriever([SALES]), client=FakeModel("Sales [1].")).ask("q")
    assert "filings" in answer.disclaimer and "Not investment advice" in answer.disclaimer