"""Turns compiled clauses into the rules the model reads for one @@RATER@@."""
from collections import defaultdict
from typing import NamedTuple

from .descriptions import UNREAD_FIELDS


class RuleSource(NamedTuple):
    section: str
    clauses: tuple

    @property
    def fields(self):
        return tuple(c.field for c in self.clauses)


class RaterRules(NamedTuple):
    sources: tuple


def rule_source(section, clauses):
    return RuleSource(section, tuple(clauses))


def rater_rules(clauses, items):
    """`items` are the written items as they stand now, `clauses` what the compiler read from them at its last run."""
    by_source = defaultdict(list)
    for clause in clauses:
        by_source[clause.source].append(clause)
    sources = []
    for source, source_clauses in by_source.items():
        item = items.get(int(source))
        if item is None:
            continue
        if any(clause.field in UNREAD_FIELDS for clause in source_clauses):
            continue
@@STALE@@        sources.append(rule_source(item.section, source_clauses))
    return RaterRules(sources=tuple(sources))
