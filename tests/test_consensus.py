import z3
from src.protocols.consensus import Consensus
from src.verifier import verify


def test_consensus_induction():
    p = Consensus()
    lemmas = p.ground_truth_invariants()
    result = verify(p, lemmas)
    assert (result.status, result.checks) == ("verified", 9)
    for subset in ([], lemmas[:1], lemmas[1:]):
        result = verify(p, subset)
        assert result.status == "failed" and result.transition_name == "Decide"
        cti = result.cti
        assert cti.pre_state["member"] == cti.post_state["member"]
        assert cti.pre_state["vote"] == cti.post_state["vote"]
        assert len({v for _, v in cti.post_state["decide"]}) >= 2


def test_reachable_decisions():
    p = Consensus()
    n, m = z3.Consts("a b", p.sorts["Node"])
    q, r = z3.Consts("left right", p.sorts["Quorum"])
    v, w = z3.Consts("red blue", p.sorts["Value"])
    x = z3.Const("X", n.sort())
    y = z3.Const("Y", q.sort())
    member = p.relations["member"][1]
    vote, decide = p.transitions()
    for intersect in (True, False):
        solver = z3.Solver()
        solver.set(timeout=5000)
        solver.add(p.init(), n != m, q != r, v != w,
                   z3.ForAll([y], z3.Or(y == q, y == r)),
                   z3.ForAll([x], member(x, q) == (x == n)),
                   z3.ForAll([x], member(x, r) == (x == (n if intersect else m))))
        if intersect:
            solver.add(*p.axioms())
        # Time-index the two mutable predicates, keeping membership shared.
        def at(name, t):
            args = p.relations[name][0]
            return z3.Function(name + str(t), *(p.sorts[s] for s in args), z3.BoolSort())

        steps = [(vote, n, v), (vote, m, w), (decide, q, v), (decide, r, v if intersect else w)]
        for t, (action, actor, value) in enumerate(steps):
            replacements = []
            for name in ("vote", "decide"):
                _, pre, post = p.relations[name]
                args = [z3.Var(i, pre.domain(i)) for i in range(2)]
                if t:
                    replacements.append((pre, at(name, t)(*args)))
                replacements.append((post, at(name, t+1)(*args)))
            bindings = [(z3.Const(key, sort), arg)
                        for (key, sort), arg in zip(action.params, (actor, value))]
            step = z3.substitute(action.formula, *bindings)
            solver.add(z3.substitute_funs(step, *replacements))
        solver.add(at("decide", 4)(q, v), at("decide", 4)(r, v if intersect else w))
        assert solver.check() == z3.sat
        if not intersect:
            solver.add(*p.axioms())
            assert solver.check() == z3.unsat


def test_strict_epr_obligations():
    """Prove all nine queries using only one ground intersection instance."""
    from src.dsl import parse_formula

    p = Consensus()
    texts = [p.safety(), *p.ground_truth_invariants()]
    invariant = z3.And(*[parse_formula(s, p) for s in texts])
    for step in [None, *p.transitions()]:
        for text in texts:
            clause = parse_formula(text, p, "post" if step else "pre")
            # Negating a universal clause makes each bound variable a witness.
            witnesses = [z3.FreshConst(clause.var_sort(i)) for i in range(clause.num_vars())]
            body = z3.substitute_vars(clause.body(), *reversed(witnesses))
            solver = z3.Solver()
            solver.set(timeout=5000)
            solver.add(z3.Not(body))
            if step is None:
                solver.add(p.init())
            else:
                solver.add(invariant, step.formula)
                if step.name == "Decide" and text == p.safety():
                    member = p.relations["member"][1]
                    node = z3.FreshConst(p.sorts["Node"])
                    left, right = witnesses[:2]
                    solver.add(member(node, left), member(node, right))
            assert solver.check() == z3.unsat, (step, text)
