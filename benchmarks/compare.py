"""Compare the prefix index with exhaustive exact search on seeded artificial text."""

import argparse
import json
import random
from fractions import Fraction
from time import perf_counter

from splitwitness.similarity import Match, PrefixIndex


def corpus(n, q, seed):
    rng = random.Random(seed)
    names = [f"term{i}" for i in range(2500)]
    templates = ("item", "issue", "received", "please", "check")
    def make():
        return frozenset([*templates, *rng.sample(names, 8)])
    training = {}
    for record in range(1, n + 1):
        training.setdefault(make(), record)
    base = list(training)
    queries = [base[i % len(base)] | {f"edit{i}"} if i % 4 == 0 else make() for i in range(q)]
    return training, queries


def exhaustive(training, query, threshold):
    best = None
    for tokens, row in training.items():
        shared = len(tokens & query)
        union = len(tokens) + len(query) - shared
        if shared * threshold.denominator < union * threshold.numerator:
            continue
        if best is None or (Fraction(shared, union), -row) > (Fraction(best.shared, best.union), -best.train_row):
            best = Match(row, shared, union)
    return best


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=int, default=2000)
    parser.add_argument("--test", type=int, default=200)
    parser.add_argument("--seed", type=int, default=24)
    args = parser.parse_args()
    if min(args.train, args.test) < 1:
        parser.error("Both corpus sizes must be positive.")
    training, queries = corpus(args.train, args.test, args.seed)
    threshold = Fraction(4, 5)
    start = perf_counter()
    index = PrefixIndex(training, threshold)
    actual = [index.best(q) for q in queries]
    indexed = perf_counter() - start
    start = perf_counter()
    expected = [exhaustive(training, q, threshold) for q in queries]
    brute = perf_counter() - start
    if [m for m, _ in actual] != expected:
        raise AssertionError("Indexed witnesses disagree with exhaustive search.")
    print(json.dumps({"seed": args.seed, "possible_pairs": len(training) * len(queries),
                      "verified_pairs": sum(n for _, n in actual), "matching_queries": sum(m is not None for m in expected),
                      "all_witnesses_equal": True, "indexed_seconds_including_build": round(indexed, 4),
                      "exhaustive_seconds": round(brute, 4)}, indent=2))


if __name__ == "__main__":
    main()
