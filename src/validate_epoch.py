"""Check an alternate finite accept witness against the original obligation."""
import json
import re
import z3
from .dsl import parse_formula
from .protocols.decentralized_lock import DecentralizedLock


def validate_accept(reply, witness):
    p = DecentralizedLock()
    s = z3.Solver()
    s.set(timeout=5000)
    domains = {}
    for name, sort in p.sorts.items():
        names = re.search(rf"  {name}: \{{([^}}]+)\}}", witness)[1].split(", ")
        values = [z3.Const(label, sort) for label in names]
        domains[name] = values
        x = z3.FreshConst(sort)
        s.add(z3.Distinct(*values), z3.ForAll([x], z3.Or(*[x == v for v in values])))
    import itertools
    for idx, title in enumerate(("Pre-state", "Post-state"), 1):
        body = witness.split(title)[1].split("Post-state")[0]
        for name, spec in p.relations.items():
            tuples = re.search(rf"  {name}: (.*)", body)[1]
            for args in itertools.product(*(domains[k] for k in spec[0])):
                fact = name + "(" + ", ".join(map(str, args)) + ")"
                s.add(spec[idx](*args) == (fact in tuples))
    step = p.transitions()[1]
    for key, sort in step.params:
        s.add(z3.Const(key, sort) == z3.Const(re.search(key + r"=([^,)]+)", witness)[1], sort))
    s.add(*p.axioms(), step.formula, z3.Not(parse_formula(p.safety(), p, "post")))
    for clause in [p.safety(), *json.loads(reply)]:
        s.add(parse_formula(clause, p))
    if s.check() != z3.sat:
        raise ValueError("Invalid alternate CTI")
