from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from rapidfuzz import fuzz, process

from chayan_semantic.modules.documents import Document
from chayan_semantic.modules.text import ASSOCIATIONS, query_terms, tokenize

TITLE_WEIGHT = 3.0
SECONDARY_WEIGHT = 1.5
BODY_WEIGHT = 1.0
SATURATION = 1.2
LENGTH_PENALTY = 0.6

ASSOCIATION_WEIGHT = 0.35
FUZZY_WEIGHT = 0.6
FUZZY_MIN_LENGTH = 4
FUZZY_MIN_SIMILARITY = 80
FUZZY_MAX_MATCHES = 3
PREFIX_MIN_LENGTH = 2
PREFIX_MAX_MATCHES = 20

Scores = NDArray[np.float32]


@dataclass(frozen=True)
class LexicalMatch:
    """BM25 per document, scaled down by the share of query terms the document lacks, and that share."""

    scores: Scores
    coverage: Scores


class LexicalIndex:
    """BM25 over weighted fields, with typo and prefix matching for terms the corpus does not contain."""

    def __init__(self, documents: Sequence[Document]) -> None:
        self._size = len(documents)
        frequencies = [_weighted_frequencies(document) for document in documents]
        lengths = np.array([sum(f.values()) for f in frequencies], dtype=np.float32)
        average_length = float(lengths.mean()) if self._size else 1.0
        self._normalizers = SATURATION * (
            1 - LENGTH_PENALTY + LENGTH_PENALTY * lengths / max(average_length, 1.0)
        )
        self._postings = self._build_postings(frequencies)
        self._vocabulary_by_initial: dict[str, list[str]] = defaultdict(list)
        for term in self._postings:
            self._vocabulary_by_initial[term[0]].append(term)

    def match(self, query: str) -> LexicalMatch:
        scores = np.zeros(self._size, dtype=np.float32)
        matched_terms = np.zeros(self._size, dtype=np.float32)
        terms = query_terms(query)
        for term in terms:
            term_scores = self._term_scores(self._alternatives(term, may_be_unfinished=term == terms[-1]))
            scores += term_scores
            matched_terms += term_scores > 0
        coverage = matched_terms / np.float32(max(len(terms), 1))
        return LexicalMatch(scores=scores * coverage**2, coverage=coverage)

    def _term_scores(self, alternatives: Sequence[tuple[str, float]]) -> Scores:
        """Rarity counts every document any spelling matches, so a rare completion cannot outrank the word."""
        best = np.zeros(self._size, dtype=np.float32)
        for alternative, weight in alternatives:
            document_ids, saturated = self._postings[alternative]
            best[document_ids] = np.maximum(best[document_ids], saturated * weight)
        matches = np.count_nonzero(best)
        return best * np.float32(np.log(1 + (self._size - matches + 0.5) / (matches + 0.5)))

    def _alternatives(self, term: str, may_be_unfinished: bool) -> list[tuple[str, float]]:
        associated = [(t, ASSOCIATION_WEIGHT) for t in ASSOCIATIONS.get(term, ()) if t in self._postings]
        if term in self._postings:
            completions = self._completions(term) if may_be_unfinished else []
            return [(term, 1.0), *associated, *completions]
        return associated + (self._completions(term) or self._corrections(term))

    def _completions(self, term: str) -> list[tuple[str, float]]:
        if len(term) < PREFIX_MIN_LENGTH or term.isdigit():
            return []
        longer = [t for t in self._neighbours(term) if t.startswith(term) and t != term]
        most_common = sorted(longer, key=self._document_count, reverse=True)[:PREFIX_MAX_MATCHES]
        return [(t, FUZZY_WEIGHT) for t in most_common]

    def _corrections(self, term: str) -> list[tuple[str, float]]:
        if len(term) < FUZZY_MIN_LENGTH or term.isdigit():
            return []
        matches = process.extract(
            term,
            self._neighbours(term),
            scorer=fuzz.ratio,
            score_cutoff=FUZZY_MIN_SIMILARITY,
            limit=FUZZY_MAX_MATCHES,
        )
        return [(match, FUZZY_WEIGHT * score / 100) for match, score, _ in matches]

    def _neighbours(self, term: str) -> list[str]:
        return self._vocabulary_by_initial.get(term[0], [])

    def _document_count(self, term: str) -> int:
        return len(self._postings[term][0])

    def _build_postings(
        self, frequencies: Sequence[Counter[str]]
    ) -> dict[str, tuple[NDArray[np.int32], Scores]]:
        collected: dict[str, tuple[list[int], list[float]]] = defaultdict(lambda: ([], []))
        for document_id, counts in enumerate(frequencies):
            for term, frequency in counts.items():
                ids, values = collected[term]
                ids.append(document_id)
                values.append(frequency)
        return {term: self._saturate(ids, values) for term, (ids, values) in collected.items()}

    def _saturate(self, ids: list[int], frequencies: list[float]) -> tuple[NDArray[np.int32], Scores]:
        document_ids = np.array(ids, dtype=np.int32)
        frequency = np.array(frequencies, dtype=np.float32)
        saturated = frequency * (SATURATION + 1) / (frequency + self._normalizers[document_ids])
        return document_ids, saturated.astype(np.float32)


def _weighted_frequencies(document: Document) -> Counter[str]:
    counts: Counter[str] = Counter()
    fields = (
        (f"{document.title} {document.kind.replace('_', ' ')}", TITLE_WEIGHT),
        (document.secondary, SECONDARY_WEIGHT),
        (document.body, BODY_WEIGHT),
    )
    for text, weight in fields:
        for term in tokenize(text):
            counts[term] += weight  # type: ignore[assignment]
    return counts
