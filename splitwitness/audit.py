"""Audit two splits in record order. Only training indexes and bounded witnesses are retained."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from fractions import Fraction

from .similarity import PrefixIndex, tokenize


@dataclass(frozen=True)
class Policy:
    keys: tuple[str, ...] = ()
    text: str | None = None
    group: str | None = None
    time: str | None = None
    threshold: Fraction = Fraction(4, 5)
    unit: str = "word"

    def __post_init__(self):
        if not self.columns:
            raise ValueError("Select at least one key, text, group or time column.")
        if any(not col.strip() for col in self.columns) or len(set(self.keys)) != len(self.keys):
            raise ValueError("Column names must be nonempty and key columns must be distinct.")
        if not isinstance(self.threshold, Fraction) or not 0 < self.threshold <= 1:
            raise ValueError("Use a Fraction greater than zero and at most one for the threshold.")
        if self.unit not in ("word", "char3"):
            raise ValueError("Token unit must be word or char3.")

    @property
    def exact_columns(self) -> tuple[str, ...]:
        return self.keys or ((self.text,) if self.text else ())

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*self.keys, *(c for c in (self.text, self.group, self.time) if c is not None))))

    def describe(self) -> dict:
        return {"keys": list(self.exact_columns), "text": self.text, "group": self.group,
                "time": self.time, "threshold": str(self.threshold), "unit": self.unit}


def _instant(raw: str, column: str, side: str, number: int) -> datetime:
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return datetime.combine(date.fromisoformat(raw), time.min, timezone.utc)
        stamp = datetime.fromisoformat(raw.removesuffix("Z") + ("+00:00" if raw.endswith("Z") else ""))
        if stamp.tzinfo is None:
            raise ValueError
        return stamp.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ValueError(f"{side} record {number}: {column!r} needs an ISO date or a timestamp with a UTC offset.") from None


@dataclass
class Observation:
    key: tuple[str, ...] | None
    text: frozenset[str]
    group: str | None
    time: datetime | None


def _observe(row: Mapping[str, str], policy: Policy, side: str, number: int) -> Observation:
    for col in policy.columns:
        if col not in row or not isinstance(row[col], str):
            raise ValueError(f"{side} record {number}: expected a string in column {col!r}.")
    key = tuple(row[col].strip() for col in policy.exact_columns)
    text = tokenize(row[policy.text], policy.unit) if policy.text else frozenset()
    group = row[policy.group].strip() if policy.group else ""
    stamp = row[policy.time].strip() if policy.time else ""
    return Observation(key if key and all(key) else None, text, group or None,
                       _instant(stamp, policy.time, side, number) if stamp else None)


@dataclass
class Check:
    id: str
    train_eligible: int = 0
    test_eligible: int = 0
    flagged_rows: int = 0
    witnesses: list[dict] = field(default_factory=list)

    def hit(self, test_row: int, train_row: int, limit: int, **evidence) -> None:
        self.flagged_rows += 1
        if len(self.witnesses) < limit:
            self.witnesses.append({"test_row": test_row, "train_row": train_row, **evidence})


def audit_rows(training: Iterable[Mapping[str, str]], evaluation: Iterable[Mapping[str, str]],
               policy: Policy, *, limit: int = 25) -> dict:
    """Audit string-valued records. Row numbers start at one in each input, excluding headers."""
    if not isinstance(limit, int) or limit < 0:
        raise ValueError("Witness limit must be a nonnegative integer.")
    enabled = {"key": policy.exact_columns, "text": policy.text, "group": policy.group, "time": policy.time}
    checks = {name: Check(name) for name, setting in enabled.items() if setting}
    keys: dict[tuple[str, ...], int] = {}
    groups: dict[str, int] = {}
    signatures: dict[frozenset[str], int] = {}
    latest = None
    latest_row = 0
    train_count = 0
    for train_count, row in enumerate(training, 1):
        item = _observe(row, policy, "Training", train_count)
        if item.key:
            checks["key"].train_eligible += 1
            keys.setdefault(item.key, train_count)
        if item.group:
            checks["group"].train_eligible += 1
            groups.setdefault(item.group, train_count)
        if item.text:
            checks["text"].train_eligible += 1
            signatures.setdefault(item.text, train_count)
        if item.time is not None:
            checks["time"].train_eligible += 1
            if latest is None or item.time > latest:
                latest, latest_row = item.time, train_count
    index = PrefixIndex(signatures, policy.threshold) if policy.text else None
    test_count = flagged = verified = 0
    for test_count, row in enumerate(evaluation, 1):
        item = _observe(row, policy, "Evaluation", test_count)
        hit = False
        for name, value, lookup in (("key", item.key, keys), ("group", item.group, groups)):
            if value is not None:
                checks[name].test_eligible += 1
                if value in lookup:
                    checks[name].hit(test_count, lookup[value], limit)
                    hit = True
        if item.text and index is not None:
            checks["text"].test_eligible += 1
            match, work = index.best(item.text)
            verified += work
            if match:
                checks["text"].hit(test_count, match.train_row, limit, shared=match.shared, union=match.union)
                hit = True
        if item.time is not None:
            checks["time"].test_eligible += 1
            if latest is not None and item.time <= latest:
                delta = latest - item.time
                lead_us = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
                checks["time"].hit(test_count, latest_row, limit, training_lead_us=lead_us)
                hit = True
        flagged += int(hit)
    complete = bool(train_count and test_count) and all(
        c.train_eligible == train_count and c.test_eligible == test_count for c in checks.values())
    search = None
    if index is not None:
        search = {"distinct_training_sets": len(signatures),
                  "possible_pairs": len(signatures) * checks["text"].test_eligible, "verified_pairs": verified}
    return {"schema": "splitwitness/v1", "policy": policy.describe(), "train_rows": train_count,
            "test_rows": test_count, "flagged_rows": flagged, "coverage_complete": complete,
            "status": "review" if flagged else ("clear" if complete else "incomplete"),
            "witness_limit": limit, "checks": [vars(c) for c in checks.values()], "search": search}
