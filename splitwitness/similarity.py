"""An exact threshold Jaccard join over nonempty token sets."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction


def tokenize(value: str, unit: str) -> frozenset[str]:
    text = " ".join(unicodedata.normalize("NFKC", value).casefold().split())
    if unit == "word":
        return frozenset(re.findall(r"[^\W_]+", text))
    if unit != "char3":
        raise ValueError("Token unit must be word or char3.")
    if len(text) < 3:
        return frozenset([text]) if text else frozenset()
    return frozenset(text[i:i + 3] for i in range(len(text) - 2))


@dataclass(frozen=True)
class Match:
    train_row: int
    shared: int
    union: int


class PrefixIndex:
    """Use one global token order for both sides of the join."""

    def __init__(self, signatures: dict[frozenset[str], int], threshold: Fraction):
        if not 0 < threshold <= 1:
            raise ValueError("Text threshold must be greater than zero and at most one.")
        self.num = threshold.numerator
        self.den = threshold.denominator
        self.documents = {row: tokens for tokens, row in signatures.items() if tokens}
        self.frequency: Counter[str] = Counter()
        self.postings: dict[str, list[int]] = defaultdict(list)
        for tokens in self.documents.values():
            self.frequency.update(tokens)
        for row, tokens in self.documents.items():
            for token in self._prefix(tokens):
                self.postings[token].append(row)

    def _prefix(self, tokens: frozenset[str]) -> list[str]:
        required = (len(tokens) * self.num + self.den - 1) // self.den
        ordered = sorted(tokens, key=lambda s: (self.frequency[s], s))
        return ordered[:len(tokens) - required + 1]

    def best(self, query: frozenset[str]) -> tuple[Match | None, int]:
        """Return the highest qualifying score, then the earliest train record, and work done."""
        candidates: set[int] = set()
        for token in self._prefix(query):
            candidates.update(self.postings.get(token, ()))
        winner = None
        verified = 0
        for row in candidates:
            other = self.documents[row]
            shorter, longer = sorted((len(query), len(other)))
            if shorter * self.den < longer * self.num:
                continue
            verified += 1
            shared = len(query & other)
            union = len(query) + len(other) - shared
            if shared * self.den < union * self.num:
                continue
            if winner is not None:
                difference = shared * winner.union - winner.shared * union
                if difference < 0 or (difference == 0 and row >= winner.train_row):
                    continue
            winner = Match(row, shared, union)
        return winner, verified
