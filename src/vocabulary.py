"""Simple relation synonyms. The Z3 declarations and transition rules stay fixed."""
import re
from copy import copy

WORDS = {"link": "holds", "semaphore": "available",
         "P": "Ready", "C": "Completed", "A": "Cancelled", "K": "Approve", "B": "Cancel",
         "member": "belongs", "vote": "select", "decide": "record"}


def swapped(original):
    view = copy(original)
    # Keep methods that index original declarations bound to the original.
    view.init = original.init
    view.transitions = original.transitions
    view.axioms = original.axioms
    view.relations = {WORDS[k]: v for k, v in original.relations.items()}
    mapping = {k: WORDS[k] for k in original.relations}

    def replace(text):
        return re.sub(r"\b(" + "|".join(mapping) + r")\b", lambda m: mapping[m[0]], text)

    view.safety = lambda: replace(original.safety())
    view.description_for_llm = lambda: replace(original.description_for_llm())
    view.ground_truth_invariants = lambda: [replace(c) for c in original.ground_truth_invariants()]
    return view
