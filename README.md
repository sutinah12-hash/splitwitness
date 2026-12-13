# SplitWitness

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-informational)
![Zero dependencies](https://img.shields.io/badge/dependencies-none-success)

Find the training rows behind suspicious evaluation examples. Pass in two CSV files and get record pairs you can investigate before trusting a benchmark score. Runs locally on Python 3.10+ with zero runtime dependencies.

## Quick start

```sh
curl -fL -o splitwitness.pyz https://github.com/sutinah12-hash/splitwitness/releases/download/v0.1.0/splitwitness.pyz   # install
python splitwitness.pyz demo --out report.html                                                                          # run
# → report.html: 5 of 8 evaluation rows flagged, with the training record behind each finding
```

Open `report.html` in a browser. Nothing is installed, uploaded or sampled.

**[Explore the example report](https://sutinah12-hash.github.io/splitwitness/)** · [Download the single-file CLI](https://github.com/sutinah12-hash/splitwitness/releases/download/v0.1.0/splitwitness.pyz) · [How the exact search works](docs/method.md)

![The example audit flags five of eight evaluation rows and shows the training record behind each finding.](assets/example-report.png)

## Try it in a minute

Download `splitwitness.pyz` from the release and run:

```sh
python splitwitness.pyz demo --out report.html
```

Open `report.html` in a browser. In the bundled support tickets, evaluation record 2 adds *sometimes* to training record 2. Eight of their nine distinct words match. Record 5 trips both the account and chronological checks. The report counts five distinct flagged evaluation records across seven rule hits. [Inspect the inputs](splitwitness/sample)

For your own files, choose checks that reflect your intended holdout. For example, a support benchmark might require new accounts and newer tickets:

```sh
python splitwitness.pyz audit train.csv test.csv --text summary --group account --time opened_at --out audit.html
```

The release also includes a Python wheel for installing the `splitwitness` console command. From a source checkout, replace `python splitwitness.pyz` with `python -m splitwitness`.

## What you can check

- **Exact key.** Repeat `--key` for a composite key, such as `--key site --key image_id`. Keys are case-sensitive strings with surrounding whitespace stripped. Leading zeros are significant. When `--text` is supplied without explicit keys, its column also serves as the exact key.
- **Text overlap.** `--text prompt --threshold 0.8` returns the highest-scoring training witness at or above the inclusive Jaccard threshold. Ties go to the earliest training record. Word sets suit short prompts or tickets. Try `--unit char3` for text without word spaces or for local OCR edits.
- **Shared group.** `--group subject_id` finds entities present on both sides of a split intended to hold out entire subjects, devices or accounts. The earliest matching training record is the witness.
- **Time boundary.** `--time captured_at` requires every evaluation timestamp to be strictly later than the latest training timestamp, across all groups. A tie counts as a violation. ISO dates mean midnight UTC. Full timestamps require a UTC offset or `Z`.

A pair is evidence to inspect. A repeated customer can be correct in a forecast about returning customers. Choose the group check when your experiment makes a claim about **unseen** customers.

## CI and sharing

```sh
python splitwitness.pyz audit train.csv test.csv --text prompt --threshold 4/5 --out audit.json --fail-on-findings
```

With `--fail-on-findings`, exit `0` means complete coverage and zero configured findings, `1` means at least one finding, and `2` means an error or incomplete coverage with zero findings. A successful report-only audit exits `0` regardless of findings. Blank values and empty token sets reduce coverage for their checks. Malformed nonempty dates and malformed CSVs produce an error.

Reports include column names, record numbers, similarity counts and relative time gaps. Raw text and group values stay out of both output formats. Row numbers are one-based **data record numbers** excluding headers and blank lines. Quoted multiline fields count as one record. Inputs use UTF-8, optionally with a BOM. The CSV reader allows fields up to 64 Mi characters.

The first 25 witnesses per check are retained by default. `--limit 0` keeps only counts. The limit never changes which records are checked. HTML reports open offline and JSON reports use the versioned `splitwitness/v1` schema.

## A published split: BANKING77

On the original intent-classification split, **6 of 3,080** evaluation questions matched a training string after edge trimming. At a word-set Jaccard threshold of **0.8**, **490 of 3,080** had a qualifying training witness, including those six. Evaluation record 6 matched training record 29 on 6 of 7 distinct words. Similar wording is expected in short questions about the same intent. These numbers measure overlap under an explicit definition; they do not measure its effect on model accuracy.

The 10,003 training records produced 9,931 distinct token sets. The search verified 147,811 of 30,587,480 possible pairs. A full exhaustive comparison checks the winning train row, numerator and denominator for every evaluation record. The public report contains only row references and statistics. [Inspect the report](https://sutinah12-hash.github.io/splitwitness/banking77.html) · [Original data at the audited revision](https://github.com/PolyAI-LDN/task-specific-datasets/tree/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data) · [Casanueva et al., Efficient Intent Detection with Dual Sentence Encoders](https://aclanthology.org/2020.nlp4convai-1.5/)

To reproduce this case from a checkout:

```sh
curl -fL -o banking-train.csv https://raw.githubusercontent.com/PolyAI-LDN/task-specific-datasets/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data/train.csv
curl -fL -o banking-test.csv https://raw.githubusercontent.com/PolyAI-LDN/task-specific-datasets/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data/test.csv
python -m splitwitness audit banking-train.csv banking-test.csv --text text --threshold 0.8 --limit 12 --out banking77.html
python -m benchmarks.banking77 banking-train.csv banking-test.csv --out docs/banking77.html
```

The last command verifies the two input SHA-256 digests, runs the exhaustive reference and reproduces the attributed public report.

## Python API

```python
from fractions import Fraction
from splitwitness import Policy, audit_rows

policy = Policy(text="prompt", threshold=Fraction(4, 5))
report = audit_rows([{"prompt": "red green blue black"}],
                    [{"prompt": "red green blue black white"}], policy)
print(report["checks"][1]["witnesses"])
# [{'test_row': 1, 'train_row': 1, 'shared': 4, 'union': 5}]
```

The API accepts iterables of string-valued mappings. The evaluation iterable is consumed once. Training keys, group identifiers and distinct text token sets are indexed in memory.

## Why an exact join?

Boundary matches matter in an audit. SplitWitness uses a globally ordered token prefix to generate candidates, applies a length bound, then verifies exact Jaccard overlap with integer arithmetic. There is no sampling step. The guarantee covers the configured token-set metric. Paraphrases with different vocabulary, target-derived features and leakage introduced during preprocessing require other checks.

On the included seeded synthetic corpus (2,000 training records × 200 evaluation records), the index verified **1,922 of 400,000** possible pairs. Exhaustive search returned the same 50 matches, with the same winning rows and scores for every query. Frequent shared prefixes can make candidate work approach the full cross product. [Proof, tokenization and benchmark](docs/method.md)

## Reproduce the checks

```sh
python -m unittest discover -s tests -v
python -m benchmarks.compare
python tools/build_zipapp.py
python dist/splitwitness.pyz demo --out docs/index.html
```

For broader data-validation suites, see [Deepchecks' train/test samples check](https://docs.deepchecks.com/stable/tabular/auto_checks/train_test_validation/plot_train_test_samples_mix.html). For creating a split using your experiment's groups or time constraints, see [scikit-learn's cross-validation guide](https://scikit-learn.org/stable/modules/cross_validation.html).

Released under the [MIT License](LICENSE).

---

If SplitWitness caught a leak you would have shipped, a ⭐ helps the next reviewer find it. Bug reports and pull requests are welcome in [Issues](https://github.com/sutinah12-hash/splitwitness/issues).
