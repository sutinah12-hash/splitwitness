import itertools
import random
import unittest
from fractions import Fraction

from splitwitness.similarity import Match, PrefixIndex, tokenize


def brute_best(training, query, threshold):
    best = None
    for tokens, row in training.items():
        if not tokens or not query:
            continue
        shared, union = len(tokens & query), len(tokens | query)
        score = Fraction(shared, union)
        if score >= threshold and (best is None or (score, -row) > best[:2]):
            best = (score, -row, Match(row, shared, union))
    return best[2] if best else None


class SimilarityTests(unittest.TestCase):
    def test_exhaustive_subsets_against_brute_force(self):
        universe = "abcde"
        subsets = [frozenset(c) for k in range(6) for c in itertools.combinations(universe, k)]
        training = {tokens: 100 - i for i, tokens in enumerate(subsets) if i % 3 == 1}
        for threshold in map(Fraction, ("1/7", "1/3", "1/2", "2/3", "4/5", "1")):
            index = PrefixIndex(training, threshold)
            for query in subsets:
                actual, _ = index.best(query)
                self.assertEqual(actual, brute_best(training, query, threshold))

    def test_seeded_corpora_and_unseen_tokens(self):
        rng = random.Random(2405)
        for _ in range(20):
            docs = {frozenset(rng.sample(range(18), rng.randrange(1, 9))): i for i in range(1, 35)}
            threshold = rng.choice([Fraction(2, 7), Fraction(1, 2), Fraction(3, 4), Fraction(1)])
            index = PrefixIndex(docs, threshold)
            for _ in range(25):
                query = frozenset(rng.sample(range(24), rng.randrange(12)))
                self.assertEqual(index.best(query)[0], brute_best(docs, query, threshold))

    def test_inclusive_rational_boundary_and_earliest_tie(self):
        training = {frozenset("abcdx"): 9, frozenset("abcdy"): 2}
        query = frozenset("abcde")
        self.assertEqual(PrefixIndex(training, Fraction(2, 3)).best(query)[0], Match(2, 4, 6))
        self.assertIsNone(PrefixIndex(training, Fraction("0.6667")).best(query)[0])

    def test_unicode_and_short_text(self):
        self.assertEqual(tokenize("Ｃafé CAFÉ note_3", "word"), {"café", "note", "3"})
        self.assertEqual(tokenize("甲乙丙丁", "char3"), {"甲乙丙", "乙丙丁"})
        self.assertEqual(tokenize("甲乙", "char3"), {"甲乙"})
        self.assertEqual(tokenize(" \t", "char3"), set())
        self.assertEqual(tokenize(" -- ", "word"), set())
