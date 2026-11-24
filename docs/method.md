# How SplitWitness finds a text witness

For each eligible evaluation record, return the training record with the highest set Jaccard score that meets the requested threshold. Break ties by the earliest training record number. The other checks use independent witnesses. An evaluation record contributes at most one count per check and one count to the headline.

## Tokenization sets the meaning of similarity

Apply Unicode NFKC normalization, case folding and whitespace collapsing. In `word` mode, tokens are contiguous Unicode alphanumeric characters. In `char3` mode they are overlapping three-code-point shingles, including normalized spaces and punctuation. A nonempty string shorter than three code points contributes itself as one shingle. Token order and multiplicity are discarded. Empty sets are ineligible and are counted in the coverage breakdown.

This definition makes reordering the words of a prompt score 1 in word mode. Use that finding to inspect the two original records. The exact key check compares strings separately and preserves case and internal spacing.

## The prefix bound

For token sets A and B, Jaccard is `|A ∩ B| / |A ∪ B|`. Let the inclusive threshold be `t = p/q` with `0 < t ≤ 1`.

1. Collapse identical training token sets, keeping the earliest row for each. Count token frequency across these distinct training sets. Order tokens by ascending frequency and then by token value. Use this same total order for both training and evaluation, with frequency zero for unseen tokens.
2. For a set of size `n`, keep a prefix of length `n − ceil(t × n) + 1`. Index the training prefixes in an inverted list and probe with the evaluation prefix. If two sets qualify, their intersection contains at least `ceil(t × n)` tokens for **each** set size, since the union is at least as large as either set. The suffix after the prefix fits at most `ceil(t × n) − 1` tokens. The first shared token in the global order must therefore occur in both prefixes.
3. Reject a candidate if `min(|A|, |B|) / max(|A|, |B|) < t`. Even complete containment could not reach the threshold.
4. Compute the exact intersection. Keep a match if `q × |A ∩ B| ≥ p × |A ∪ B|`. Compare two qualifying scores by cross multiplication. Threshold and tie decisions use integers; decimals in the HTML are for display.

This is an application of established prefix filtering for set joins. The implementation, tests and report format in this repository are original. [Xiao et al., Efficient Similarity Joins for Near-Duplicate Detection](https://archives.iw3c2.org/www2008/papers/pdf/p131-xiaoA.pdf) · [Implementation](../splitwitness/similarity.py)

## Reproduce the comparison

```sh
python -m benchmarks.compare --train 2000 --test 200 --seed 24
```

The generator gives each record a five-token common template and eight sampled terms. Every fourth evaluation record is a training record plus one extra token. The script compares the exact winning row and the unreduced intersection/union counts for **every query**, including queries with no match. On Python 3.12 the default fixture produced 1,922 full verifications, 400,000 possible pairs, and 50 matching queries. The timing printed by the script includes index construction and depends on the machine.

The unit tests also exhaust all evaluation subsets of a five-token vocabulary against a fixed training subset at six thresholds. They check random corpora, unseen tokens, empty sets, equality at the exact threshold and deterministic ties. [Tests](../tests/test_similarity.py)

## Resource use and interpretation

The index holds distinct training token sets, prefix postings, key tuples and group identifiers. A query collects its candidates in memory. The evaluation input is streamed, with at most the configured witness limit retained per rule. For common prefixes, low thresholds or very long texts, both candidate count and memory use can be substantial. Use an explicit holdout policy and choose input sizes that fit the machine.

`possible_pairs` counts distinct nonempty training token sets times eligible evaluation records. `verified_pairs` counts candidates that reached exact intersection after the prefix and length filters. Identical token sets are collapsed only on the training side. Coverage and headline counts always refer to original records.
