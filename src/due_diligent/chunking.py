"""Cut 10-K sections into small, labelled chunks for search (filings Q&A).

A chunk is a few paragraphs from one section of one filing, about CHUNK_MAX_WORDS words,
plus everything needed to cite it: company, filing date, accession and Item. Chunks never
cross a section boundary, so every chunk belongs to exactly one Item.

No LLM or vector database here: just text in, chunks out, so it's all tested offline.
"""
from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass

from due_diligent import config
from due_diligent.edgar import Filing
from due_diligent.filings import find_sections

logger = logging.getLogger(__name__)

# The sections we index, and the names used in citations
RAG_ITEMS = {
    "1": "Business",
    "1a": "Risk Factors",
    "7": "Management's Discussion and Analysis",
}

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

@dataclass(frozen=True)
class Chunk:
    """One searchable piece of a filing, and where it came from."""
    id: str            # "AAPL-0000320193-25-000079-1a-007": unique and stable across rebuilds
    ticker: str
    company: str
    form: str
    accession: str
    filing_date: str
    report_date: str
    item: str          # "1", "1a" or "7"
    position: int      # 0 for the section's first chunk, 1 for the next...
    text: str

    @property
    def item_name(self) -> str:
        return f"Item {self.item.upper()} {RAG_ITEMS.get(self.item, '')}".strip()

    @property
    def citation(self) -> str:
        """What a reader needs to find the passage: 'Apple Inc. (AAPL), 10-K filed 2025-10-31, Item 1A Risk Factors'."""
        return f"{self.company} ({self.ticker}), {self.form} filed {self.filing_date}, {self.item_name}"

    @property
    def embed_text(self) -> str:
        """The text that gets embedded: a short header, then the passage.

        A paragraph like "Revenue grew 6% on higher services sales" doesn't say whose revenue.
        The header puts the company and section into the vector, so a question that names
        the company finds the right filing.
        """
        return f"{self.company} ({self.ticker}) {self.form}, {self.item_name}:\n{self.text}"

    def metadata(self) -> dict:
        """Everything but id and text, for the vector database (which stores only str/int/float/bool)."""
        data = asdict(self)
        del data["id"], data["text"]
        return data

def _words(text: str) -> int:
    return len(text.split())


def split_paragraphs(section: str, max_words: int = config.CHUNK_MAX_WORDS) -> list[str]:
    """The section's lines (filing_text gives one paragraph per line), with very long ones cut at sentence ends.

    A paragraph longer than max_words is cut into sentence groups. A single sentence longer
    than max_words (rare: usually a table row) is cut by words.
    """
    pieces: list[str] = []
    for line in section.splitlines():
        line = line.strip()
        if not line:
            continue
        if _words(line) <= max_words:
            pieces.append(line)
            continue
        group: list[str] = []
        for sentence in _SENTENCE_END.split(line):
            words = sentence.split()
            while len(words) > max_words:  # one huge "sentence": cut it by words
                pieces.append(" ".join(words[:max_words]))
                words = words[max_words:]
            sentence = " ".join(words)
            if group and _words(" ".join(group + [sentence])) > max_words:
                pieces.append(" ".join(group))
                group = []
            if sentence:
                group.append(sentence)
        if group:
            pieces.append(" ".join(group))
    return pieces


def pack_paragraphs(paragraphs: list[str], max_words: int = config.CHUNK_MAX_WORDS,
                    overlap_words: int = config.CHUNK_OVERLAP_WORDS) -> list[str]:
    """Join paragraphs into chunks of at most about max_words words.

    Overlap: a new chunk starts with the previous chunk's last paragraph(s), up to overlap_words,
    so a sentence that leans on the one before it ("This decline was due to...") keeps its context.
    """
    chunks: list[str] = []
    current: list[str] = []
    for paragraph in paragraphs:
        if current and _words("\n".join(current + [paragraph])) > max_words:
            chunks.append("\n".join(current))
            carry: list[str] = []
            for previous in reversed(current):
                if _words("\n".join([previous] + carry)) > overlap_words:
                    break
                carry.insert(0, previous)
            # Only carry if the new paragraph still fits; otherwise start clean
            current = carry if _words("\n".join(carry + [paragraph])) <= max_words else []
        current.append(paragraph)
    if current:
        chunks.append("\n".join(current))
    return chunks


def chunk_filing(filing: Filing, text: str, items: dict[str, str] = RAG_ITEMS,
                 max_words: int = config.CHUNK_MAX_WORDS,
                 overlap_words: int = config.CHUNK_OVERLAP_WORDS) -> list[Chunk]:
    """Every chunk of the chosen sections of one filing. A missing section is logged and skipped.

    max_words and overlap_words default to config; week 8's chunk-size experiment passes others.
    """
    sections = find_sections(text)
    chunks: list[Chunk] = []
    for item in items:
        if item not in sections:
            logger.warning("%s: Item %s not found, skipping it", filing.ticker, item.upper())
            continue
        pieces = pack_paragraphs(split_paragraphs(sections[item], max_words), max_words, overlap_words)
        for position, chunk_text in enumerate(pieces):
            chunks.append(Chunk(
                id=f"{filing.ticker}-{filing.accession}-{item}-{position:03d}",
                ticker=filing.ticker, company=filing.company, form=filing.form,
                accession=filing.accession, filing_date=filing.filing_date,
                report_date=filing.report_date, item=item, position=position, text=chunk_text,
            ))
    return chunks