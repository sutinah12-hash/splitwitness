"""Check every published BANKING77 evaluation query against exhaustive search."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from splitwitness import Policy, audit_rows
from splitwitness.cli import write_report
from splitwitness.similarity import Match, tokenize

from .compare import exhaustive


def load(path, expected_sha):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_sha:
        raise ValueError(f"Input differs from the documented BANKING77 snapshot: {path.name}")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("train", type=Path)
    parser.add_argument("test", type=Path)
    parser.add_argument("--out", type=Path, help="Save an attributed report with 12 retained witnesses per check.")
    args = parser.parse_args()
    train = load(args.train, "b06e26ac675513959a63135f11b94ea7786ed02da65db93a5650d8838cbc664b")
    test = load(args.test, "d12d6e3bc4c3103966ae786dc435913c0c563dfa328f5a3646d0e62cfeeb474d")
    policy = Policy(text="text")
    report = audit_rows(train, test, policy, limit=len(test))
    checks = {c["id"]: c for c in report["checks"]}
    indexed = {w["test_row"]: Match(w["train_row"], w["shared"], w["union"]) for w in checks["text"]["witnesses"]}
    training_sets = {}
    for i, row in enumerate(train, 1):
        tokens = tokenize(row["text"], policy.unit)
        if tokens:
            training_sets.setdefault(tokens, i)
    exhaustive_hits = 0
    for j, row in enumerate(test, 1):
        winner = exhaustive(training_sets, tokenize(row["text"], policy.unit), policy.threshold)
        if winner != indexed.get(j):
            raise AssertionError(f"Different winning pair for evaluation record {j}")
        exhaustive_hits += int(winner is not None)
    exact_train = {r["text"].strip() for r in train if r["text"].strip()}
    exact_hits = sum(r["text"].strip() in exact_train for r in test)
    if exact_hits != checks["key"]["flagged_rows"]:
        raise AssertionError("Exact key count differs")
    if args.out:
        if args.out.resolve() in {args.train.resolve(), args.test.resolve()}:
            raise ValueError("Choose a separate output file.")
        report["source"] = {
            "name": "BANKING77 · PolyAI",
            "url": "https://github.com/PolyAI-LDN/task-specific-datasets/tree/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data",
        }
        report["witness_limit"] = 12
        for check in report["checks"]:
            check["witnesses"] = check["witnesses"][:12]
        write_report(args.out, report, demo=False)
    print(json.dumps({"train_rows": len(train), "test_rows": len(test), "exact_key_hits": exact_hits,
                      "text_hits": exhaustive_hits, **report["search"], "all_witnesses_equal": True}, indent=2))


if __name__ == "__main__":
    main()
