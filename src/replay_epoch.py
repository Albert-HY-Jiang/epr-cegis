import csv
import json
from pathlib import Path
from collections import Counter
import z3
from .protocols.decentralized_lock import DecentralizedLock
from .dsl import parse_formula
from .verifier import verify

root = Path("results/thinking-epoch-01")
p = DecentralizedLock()


def check(*facts):
    s = z3.Solver()
    s.set(timeout=5000)
    s.add(*p.axioms(), *facts)
    return s.check()


def trace_checks():
    # Unroll a real round trip A -> B -> A -> B so B retains a stale transfer.
    solver = z3.Solver()
    solver.set(timeout=5000)
    b = z3.Const("other", p.node)
    one, two, three = z3.Consts("one two three", p.epoch)
    le = p.relations["le"][1]
    solver.add(*p.axioms(), p.init(), b != p.n0, z3.Distinct(p.zero,one,two,three), le(one,two), le(two,three))
    grant, accept = p.transitions()
    previous = []
    checks = []
    for i,(step,args) in enumerate([(grant,[p.n0,b,one]), (accept,[b,one]),
                                    (grant,[b,p.n0,two]), (accept,[p.n0,two]),
                                    (grant,[p.n0,b,three]), (accept,[b,three])],1):
        bindings = [(z3.Const(k,sort), val) for (k,sort),val in zip(step.params,args)]
        formula = z3.substitute(step.formula,*bindings)
        current, post = [], []
        for name,(types,pre,nxt) in p.relations.items():
            if pre.eq(nxt):
                continue
            sorts = [p.sorts[t] for t in types]
            f = z3.Function(name+str(i),*sorts,z3.BoolSort())
            body = f(*(z3.Var(j,t) for j,t in enumerate(sorts)))
            current.append((pre,body))
            post.append((nxt,body))
        solver.add(z3.substitute_funs(formula,*(previous+post)))
        checks.append(current)
        previous = current
    assert solver.check() == z3.sat
    def falsify(expr):
        for i,subs in enumerate(checks,1):
            if solver.check(z3.Not(z3.substitute_funs(expr,*subs))) == z3.sat:
                return f"violated at step {i}"
        return "unresolved"
    return falsify


def main():
    falsify = trace_checks()
    extended = p.ground_truth_invariants() + [
        "forall N:Node, M:Node, A:Epoch, B:Epoch. (held(N) and ep(N,A) and ep(M,B)) => le(B,A)",
        "forall N:Node, M:Node, A:Epoch, B:Epoch, E:Epoch. (transfer(E,N) and ep(N,A) and not le(E,A) and ep(M,B)) => le(B,E)",
    ]
    assert verify(p, extended).status == "verified"
    extra = z3.And(*[parse_formula(t,p) for t in extended])
    assert verify(p, p.ground_truth_invariants()).status == "verified"
    ref = z3.And(*[parse_formula(t,p) for t in [p.safety(), *p.ground_truth_invariants()]])
    rows, cache, details = [], {}, []
    for path in sorted(root.glob("*/requests.json")):
        for a in json.loads(path.read_text()):
            if not (a["parse_error"] or "").startswith("DSL"):
                continue
            texts = json.loads(a["response"])
            result = verify(p, texts)
            key = f'{path.parent.name}-{a["request_id"]}'
            print(key, a["mode"], result.status, result.transition_name, result.violated_conjunct)
            details.append(dict(id=key, clauses=texts, status=result.status, checks=result.checks,
                                cti=result.cti.format_readable() if result.cti else None))
            for t in texts:
                if t not in cache:
                    expr = parse_formula(t,p)
                    if check(z3.Not(expr)) == z3.unsat:
                        label = "axioms"
                    elif check(ref,z3.Not(expr)) == z3.unsat:
                        label = "reference"
                    elif check(p.init(),z3.Not(expr)) == z3.sat:
                        label = "initial violation"
                    else:
                        label = falsify(expr)
                        if label == "unresolved" and check(ref,extra,z3.Not(expr)) == z3.unsat:
                            label = "extended proof"
                    cache[t] = label
                rows.append(dict(id=key, mode=a["mode"], clause=t, classification=cache[t]))
    print(Counter(cache.values()),Counter(r["classification"] for r in rows))
    for t,v in cache.items():
        if v == "unresolved":
            print(t)
    (root/"recovered.json").write_text(json.dumps(details,indent=2))
    with (root/"clauses.csv").open("w",newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
