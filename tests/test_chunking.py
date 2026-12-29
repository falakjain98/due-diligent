"""Chunking tests: paragraphs in, labelled chunks out. No network, no model."""
from due_diligent.chunking import Chunk, chunk_filing, pack_paragraphs, split_paragraphs
from due_diligent.edgar import Filing
from test_filings import FILING_HTML
from due_diligent.filings import filing_text

FILING = Filing(ticker="AAPL", cik=320193, company="Apple Inc.", form="10-K",
                accession="0000320193-25-000079", filing_date="2025-10-31",
                report_date="2025-09-27", document="aapl-20250927.htm")

def words(n: int, word: str = "w") -> str:
    return " ".join([word] * n)

def test_short_paragraphs_are_kept_as_they_are():
    assert split_paragraphs("One.\n\nTwo two.\n", max_words=10) == ["One.", "Two two."]

def test_long_paragraph_is_cut_at_sentence_ends():
    paragraph = "A a a a. B b b b. C c c c."
    assert split_paragraphs(paragraph, max_words=8) == ["A a a a. B b b b.", "C c c c."]

def test_one_huge_sentence_is_cut_by_words():
    pieces = split_paragraphs(words(25), max_words=10)
    assert [len(p.split()) for p in pieces] == [10, 10, 5]

def test_paragraphs_are_packed_up_to_the_limit():
    chunks = pack_paragraphs([words(40), words(40), words(40)], max_words=100, overlap_words=0)
    assert [len(c.split()) for c in chunks] == [80, 40]

def test_next_chunk_repeats_a_short_last_paragraph():
    chunks = pack_paragraphs([words(60, "a"), words(20, "b"), words(60, "c")], max_words=100, overlap_words=30)
    assert chunks[1].startswith("b")      # the 20-word paragraph is carried over
    assert chunks[1].split()[-1] == "c"

def test_no_overlap_when_the_last_paragraph_is_long():
    chunks = pack_paragraphs([words(60, "a"), words(60, "b")], max_words=100, overlap_words=30)
    assert chunks == [words(60, "a"), words(60, "b")]

def test_no_chunk_is_much_bigger_than_the_limit():
    paragraphs = split_paragraphs("\n".join(words(n) + "." for n in (5, 90, 30, 150, 12, 70)), max_words=100)
    assert all(len(c.split()) <= 100 for c in pack_paragraphs(paragraphs, max_words=100, overlap_words=40))

def test_chunk_filing_labels_every_chunk_with_its_section():
    chunks = chunk_filing(FILING, filing_text(FILING_HTML))
    assert [c.item for c in chunks] == ["1", "1a", "7"]   # Item 8 is not indexed
    risk = chunks[1]
    assert risk.id == "AAPL-0000320193-25-000079-1a-000"
    assert "Competition is intense" in risk.text
    assert risk.citation == "Apple Inc. (AAPL), 10-K filed 2025-10-31, Item 1A Risk Factors"

def test_embed_text_starts_with_company_and_section():
    chunk = chunk_filing(FILING, filing_text(FILING_HTML))[2]
    assert chunk.embed_text.startswith("Apple Inc. (AAPL) 10-K, Item 7 Management's Discussion and Analysis:\n")

def test_missing_section_is_skipped():
    text = "Item 1. Business\nWe make things.\nItem 2. Properties\nOffices."
    assert [c.item for c in chunk_filing(FILING, text)] == ["1"]

def test_metadata_round_trips_into_a_chunk():
    chunk = chunk_filing(FILING, filing_text(FILING_HTML))[0]
    assert Chunk(id=chunk.id, text=chunk.text, **chunk.metadata()) == chunk

def test_chunk_filing_takes_a_smaller_chunk_size():
    text = filing_text(FILING_HTML)
    default, small = chunk_filing(FILING, text), chunk_filing(FILING, text, max_words=8, overlap_words=0)
    assert len(small) > len(default)
    assert all(len(c.text.split()) <= 8 for c in small)