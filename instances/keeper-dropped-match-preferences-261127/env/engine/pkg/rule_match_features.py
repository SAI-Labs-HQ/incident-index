"""Model inputs: how well the @@SHOWN@@ fits what the @@RATER@@ wrote, one number per group of fields.

A written item adds its importance when the @@SHOWN@@ meets every clause of the group in it and takes it off when not.
"""
from .rules_files import load_clauses, load_descriptions, load_items, load_profiles
from .rules import rater_rules

IMPORTANCE = {"dealbreaker": 1.5, "very_important": 1.0, "somewhat_important": 0.6, "nice_to_have": 0.3}

RULE_GROUPS = @@GROUPS@@


def age_gap(@@RATER_@@, @@SHOWN_@@):
    return abs(@@RATER_@@["age"] - @@SHOWN_@@["age"]) / 10


# inputs that come from the sign-up data of the two people, not from a written rule
PROFILE_INPUTS = {
    "age_gap": age_gap,
@@PROFILE@@}


def group_score(rules, description, fields):
    score = 0.0
    for source in rules.sources:
        clauses = [c for c in source.clauses if c.field in fields]
        if clauses:
            met = all(description.get(c.field) in c.values for c in clauses)
            score += IMPORTANCE[source.section] * (1 if met else -1)
    return score


class Inputs:
    """Loads the data once and computes any input by name for a pair."""

    def __init__(self):
        items, clauses = load_items(), load_clauses()
        self.descriptions, self.profiles = load_descriptions(), load_profiles()
        self.rules = {r: rater_rules(c, items.get(r, {})) for r, c in clauses.items()}

    def value(self, name, rater_id, shown_id, description=None):
        if name in RULE_GROUPS:
            rules = self.rules.get(rater_id)
            return group_score(rules, description or self.descriptions[shown_id], RULE_GROUPS[name]) if rules else 0.0
        return float(PROFILE_INPUTS[name](self.profiles[rater_id], self.profiles[shown_id]))


def known_inputs():
    return [*RULE_GROUPS, *PROFILE_INPUTS]
