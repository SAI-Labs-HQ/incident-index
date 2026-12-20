"""Reads the written @@PREFS@@ and what @@COMPILER@@ made of them."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple, Optional

DATA = Path(__file__).resolve().parents[1] / "data"


class WrittenItem(NamedTuple):
    section: str            # dealbreaker, very_important, somewhat_important, nice_to_have
    statement: str          # the @@RATER@@'s own words


class Clause(NamedTuple):
    source: str             # id of the written item the clause was compiled from
    field: str              # field of the @@SHOWN@@ description it reads
    values: tuple           # values that satisfy it
    source_excerpt: Optional[str]


def _lines(name):
    with open(DATA / name, encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def load_items():
    """{@@RATER@@ id: {item id: WrittenItem}}, as the @@RATER@@s have them today."""
    out = defaultdict(dict)
    for r in _lines("written_items.jsonl"):
        out[r["@@RID@@"]][r["item"]] = WrittenItem(r["section"], r["statement"])
    return dict(out)


def load_clauses():
    """{@@RATER@@ id: [Clause]} from the last @@COMPILER@@ run."""
    out = defaultdict(list)
    for r in _lines("clauses.jsonl"):
        out[r["@@RID@@"]].append(Clause(str(r["source"]), r["field"], tuple(r["values"]), r["source_excerpt"]))
    return dict(out)


def load_descriptions():
    return {r["@@SID@@"]: r["fields"] for r in _lines("@@DESC_FILE@@.jsonl")}


def load_profiles():
    """Sign-up data of everyone, both sides: {id: {"age": int, "@@ORIGIN@@": str}}."""
    with open(DATA / "profiles.csv", newline="") as f:
        return {r["id"]: {"age": int(r["age"]), "@@ORIGIN@@": r["@@ORIGIN@@"]} for r in csv.DictReader(f)}


def load_pairs():
    """[(@@RATER@@ id, @@SHOWN@@ id, base score, outcome, split)]"""
    with open(DATA / "pairs.csv", newline="") as f:
        return [(r["@@RID@@"], r["@@SID@@"], float(r["base_score"]), int(r["@@OUTCOME@@"]), r["split"]) for r in csv.DictReader(f)]
