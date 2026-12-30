"""Retrieval tests with a fake embedder and a fake reranking model. Chroma runs in memory."""
import uuid
from types import SimpleNamespace

import chromadb
from chromadb.config import Settings

from due_diligent.chunking import Chunk
from due_diligent.retrieval import (FilingIndex, KeywordIndex, LLMReranker, PassageScore, RerankReply,
                                    Retriever, drop_duplicates, overlap, reciprocal_rank_fusion, tokenize)

def chunk(ticker: str, item: str, position: int, text: str) -> Chunk:
    return Chunk(id=f"{ticker}-acc-{item}-{position:03d}", ticker=ticker, company=f"{ticker} Corp", form="10-K",
                 accession="acc", filing_date="2025-10-31", report_date="2025-09-27",
                 item=item, position=position, text=text)

CHUNKS = [
    chunk("AAPL", "1a", 0, "Competition in smartphones is intense and could reduce margins."),
    chunk("AAPL", "7", 0, "Services revenue grew because of App Store and advertising."),
    chunk("NVDA", "1a", 0, "Export controls on data center chips to China could hurt sales."),
    chunk("NVDA", "7", 0, "Data center revenue grew on demand for AI accelerators."),
]

class FakeEmbedder:
    """Bag of words: each word adds 1 to one of 64 slots. Shared words -> similar vectors."""
    model = "fake-embed"
    def __init__(self):
        self.tokens_used = 0
        self.calls = 0
    def embed(self, texts):
        self.calls += 1
        vectors = []
        for text in texts:
            vector = [0.0] * 64
            for word in tokenize(text):
                vector[sum(map(ord, word)) % 64] += 1
            vectors.append(vector if any(vector) else [1.0] + [0.0] * 63)
        self.tokens_used += sum(len(t.split()) for t in texts)
        return vectors

def make_index(chunks=CHUNKS) -> FilingIndex:
    client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    collection = client.get_or_create_collection(f"test_{uuid.uuid4().hex}", embedding_function=None,
                                                 configuration={"hnsw": {"space": "cosine"}})
    index = FilingIndex(collection, FakeEmbedder())
    index.add(chunks)
    return index

def test_tokenize_drops_stop_words_and_keeps_terms():
    assert tokenize("What are the risks of export controls for NVDA?") == ["risks", "export", "controls", "nvda"]

def test_add_skips_chunks_already_stored():
    index = make_index()
    calls = index.embedder.calls
    assert index.add(CHUNKS) == 0 and index.embedder.calls == calls  # nothing new: no embedding call
    assert index.add(CHUNKS + [chunk("MSFT", "7", 0, "Cloud grew.")]) == 1
    assert index.count() == 5

def test_all_chunks_round_trips():
    assert sorted(c.id for c in make_index().all_chunks()) == sorted(c.id for c in CHUNKS)

def test_vector_search_finds_the_closest_chunk():
    hits = make_index().vector_search("export controls China chips", n=2)
    assert hits[0].id == "NVDA-acc-1a-000"

def test_vector_search_can_filter_by_ticker():
    hits = make_index().vector_search("revenue grew", n=4, tickers=["aapl"])
    assert {h.ticker for h in hits} == {"AAPL"}

def test_keyword_search_ranks_exact_terms_and_skips_non_matches():
    hits = KeywordIndex(CHUNKS).search("App Store advertising", n=4)
    assert hits[0].id == "AAPL-acc-7-000"
    assert all("store" in tokenize(h.embed_text) or "advertising" in tokenize(h.embed_text)
               or "app" in tokenize(h.embed_text) for h in hits)

def test_rrf_rewards_items_both_lists_agree_on():
    fused = reciprocal_rank_fusion([["a", "b", "e"], ["c", "b", "d"]])
    assert fused[0] == "b"              # ranked 2nd in both beats 1st in one only
    assert set(fused) == {"a", "b", "c", "d", "e"}

class FakeParseClient:
    def __init__(self, scores):
        self.scores = scores
        self.responses = self
        self.sent = []
    def parse(self, **kwargs):
        self.sent.append(kwargs)
        parsed = None if self.scores is None else RerankReply(scores=[PassageScore(passage=p, score=s) for p, s in self.scores])
        return SimpleNamespace(output_parsed=parsed, usage=SimpleNamespace(input_tokens=500, output_tokens=30))

def test_reranker_sorts_by_score_and_keeps_order_on_ties():
    reranker = LLMReranker(client=FakeParseClient([(1, 1), (2, 3), (3, 1), (4, 3)]))
    order = [c.id for c in reranker.rerank("q", CHUNKS)]
    assert order == [CHUNKS[1].id, CHUNKS[3].id, CHUNKS[0].id, CHUNKS[2].id]
    assert reranker.tokens_in == 500

def test_reranker_puts_skipped_passages_last_and_ignores_bad_numbers():
    reranker = LLMReranker(client=FakeParseClient([(3, 2), (9, 3)]))
    assert [c.id for c in reranker.rerank("q", CHUNKS)][0] == CHUNKS[2].id

def test_reranker_falls_back_to_fused_order_with_no_reply():
    assert LLMReranker(client=FakeParseClient(None)).rerank("q", CHUNKS) == CHUNKS

def test_retriever_hybrid_records_every_step():
    result = Retriever(make_index(), hybrid=True, candidates=4, top_k=2).search("NVDA export controls")
    assert len(result.chunks) == 2 and result.chunks[0].id == "NVDA-acc-1a-000"
    assert result.vector_ids and result.keyword_ids and not result.reranked
    assert set(result.fused_ids) >= set(result.keyword_ids)

def test_retriever_vector_only_skips_keywords():
    result = Retriever(make_index(), hybrid=False, candidates=4, top_k=3).search("revenue grew")
    assert result.keyword_ids == [] and len(result.chunks) == 3

def test_retriever_uses_the_reranker_order():
    client = FakeParseClient([(1, 0), (2, 0), (3, 0), (4, 3)])
    result = Retriever(make_index(), reranker=LLMReranker(client=client), candidates=4, top_k=1).search("x")
    assert result.reranked and result.chunks[0].id == result.fused_ids[3]
# --- week 8 --------------------------------------------------------------------------------

def test_overlap_and_drop_duplicates():
    paragraph = " ".join(f"word{i}" for i in range(40))
    a = chunk("AVGO", "1", 17, paragraph + " plus business detail")
    b = chunk("AVGO", "7", 6, paragraph + " plus results detail")          # same paragraph, other Item
    c = chunk("AVGO", "7", 7, "Completely different text about VMware cloud foundation revenue growth.")
    assert overlap(a.text, b.text) > 0.8 and overlap(a.text, c.text) == 0
    kept, dropped = drop_duplicates([a, b, c], top_k=2)
    assert [k.id for k in kept] == [a.id, c.id] and dropped == [b.id]

def test_retriever_dedupe_fills_top_k_from_the_next_candidates():
    paragraph = "Export controls on data center chips to China could hurt sales and margins this year."
    chunks = CHUNKS + [chunk("NVDA", "1", 0, paragraph.replace("hurt", "reduce") + " " + CHUNKS[2].text)]
    index = make_index(chunks)
    plain = Retriever(index, hybrid=True, top_k=3, dedupe=False).search("export controls China")
    deduped = Retriever(index, hybrid=True, top_k=3, dedupe=True).search("export controls China")
    assert len(deduped.chunks) == 3 and deduped.duplicate_ids and not plain.duplicate_ids
    assert len({c.text for c in deduped.chunks}) == 3

def test_tokenize_drops_possessives_so_company_names_match():
    assert tokenize("What are Tesla's main risks?") == ["tesla", "main", "risks"]
    assert tokenize("the company’s products") == ["company", "products"]        # curly apostrophe
    assert tokenize("Tesla, Inc. (TSLA) 10-K") == ["tesla", "inc", "tsla", "10-k"]

def test_keyword_search_finds_the_company_named_with_a_possessive():
    # Before the fix, "tesla's" never matched "Tesla" in the header, so P&G's chunk (which
    # shares "suppliers") won. Three companies, because BM25 gives a word in half the chunks no weight.
    names = {"TSLA": "Tesla", "PG": "Procter", "HD": "Home Depot"}
    chunks = [chunk("TSLA", "1a", 0, "Shortages of battery cells could delay production."),
              chunk("PG", "1a", 0, "Our suppliers may fail to deliver raw materials and packaging."),
              chunk("HD", "1a", 0, "Store traffic depends on the housing market.")]
    for c in chunks:  # make the header carry the real company names, as in the index
        object.__setattr__(c, "company", names[c.ticker])
    hits = KeywordIndex(chunks).search("What are Tesla's main risks from suppliers?")
    assert hits[0].ticker == "TSLA"