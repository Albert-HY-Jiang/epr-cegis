"""Finite model presentation for universal relational DSL counterexamples."""
import z3
from .dsl import parse_formula


def chain(domain, facts):
    """A partial order must not be printed as if incomparable pairs were ordered."""
    pairs = set(facts)
    ordered = sorted(domain, key=lambda a: sum((b, a) in pairs for b in domain))
    if pairs == {(a, b) for i, a in enumerate(ordered) for b in ordered[i:]}:
        return ordered


def witness(protocol, cti):
    """Find the lexicographically first falsifying assignment in this fixed model."""
    post = cti.post_state is not None
    state = cti.post_state if post else cti.pre_state
    clause = parse_formula(cti.violated_conjunct, protocol, "post" if post else "pre")
    solver = z3.Solver()
    elements = {}
    for name, labels in cti.universe.items():
        domain = [z3.Const(label, protocol.sorts[name]) for label in sorted(labels)]
        elements[name] = domain
        solver.add(z3.Distinct(*domain))
    bindings = []
    names = {spec[2 if post else 1]: name for name, spec in protocol.relations.items()}

    def ground(expr):
        if z3.is_quantifier(expr):
            # DSL permits nested universals only in positive positions.
            args = []
            for i in range(expr.num_vars()):
                domain = elements[str(expr.var_sort(i))]
                var = z3.FreshConst(expr.var_sort(i))
                solver.add(z3.Or(*[var == v for v in domain]))
                bindings.append((str(expr.var_name(i)), var, domain))
                args.append(var)
            return ground(z3.substitute_vars(expr.body(), *reversed(args)))
        if not expr.num_args():
            return expr
        return expr.decl()(*(ground(x) for x in expr.children()))

    body = ground(clause)
    for decl, name in names.items():
        from itertools import product
        sorts = protocol.relations[name][0]
        facts = set(state[name])
        for args in product(*(elements[s] for s in sorts)):
            solver.add(decl(*args) == (tuple(map(str, args)) in facts))
    solver.add(z3.Not(body))
    chosen = []
    for name, var, domain in bindings:
        value = next(v for v in domain if solver.check(var == v) == z3.sat)
        solver.add(var == value)
        chosen.append((name, str(value)))
    if solver.check() != z3.sat:
        raise ValueError("CTI does not falsify the reported clause")
    model = solver.model()

    def render(expr):
        args = expr.children()
        if expr.decl() in names:
            text = names[expr.decl()] + "(" + ", ".join(str(model.eval(a)) for a in args) + ")"
        elif z3.is_not(expr):
            text = "not " + render(args[0])
        elif z3.is_true(expr) or z3.is_false(expr):
            return str(expr)
        else:
            op = {z3.Z3_OP_AND: "and", z3.Z3_OP_OR: "or", z3.Z3_OP_IMPLIES: "=>",
                  z3.Z3_OP_EQ: "==", z3.Z3_OP_DISTINCT: "!="}[expr.decl().kind()]
            parts = [render(a) if z3.is_bool(a) else str(model.eval(a)) for a in args]
            text = "(" + (" " + op + " ").join(parts) + ")"
        return f"{text}={model.eval(expr)}"

    return chosen, render(body)


def distilled(protocol, cti):
    bindings, formula = witness(protocol, cti)
    aliases = {v: f"{s}{i}" for s, vs in cti.universe.items() for i, v in enumerate(sorted(vs))}
    def fact(name, args):
        return f"{name}({', '.join(aliases[a] for a in args)})"

    lines = [f"Failure: {cti.failure_type}", "Violated: " + cti.violated_conjunct]
    if cti.transition_name:
        args = ", ".join(f"{k}={aliases[v]}" for k, v in cti.transition_params.items())
        lines.append(f"Transition: {cti.transition_name}({args})")
    lines.append("Witness: " + (", ".join(f"{k}={aliases[v]}" for k,v in bindings) or "(ground)"))
    for raw in sorted(aliases, key=len, reverse=True):
        formula = formula.replace(raw, aliases[raw])
    lines.append(("Post" if cti.post_state is not None else "Initial") + " formula: " + formula)
    lines.append("Universe: " + ", ".join(aliases.values()))
    focus = set(cti.transition_params.values()) | {v for _, v in bindings}
    relevant, background, delta = [], [], []
    for key, tuples in cti.pre_state.items():
        sorts = protocol.relations[key][0]
        order = None
        if len(sorts) == 2 and sorts[0] == sorts[1]:
            order = chain(cti.universe[sorts[0]], tuples)
        if order:
            lines.append(f"Order ({key}, reflexive): " + " < ".join(aliases[v] for v in order))
        else:
            for t in sorted(tuples):
                target = relevant if not t or focus.intersection(t) else background
                target.append(fact(key, t))
        if cti.post_state is not None:
            old, new = set(tuples), set(cti.post_state[key])
            delta.extend("-" + fact(key,t) for t in sorted(old-new))
            delta.extend("+" + fact(key,t) for t in sorted(new-old))
    lines.extend(["Pre-state (unlisted facts false):",
                  "Relevant: " + (", ".join(relevant) or "(none)"),
                  "Background: " + (", ".join(background) or "(none)")])
    if cti.post_state is not None:
        lines.append("Delta: " + (", ".join(delta) or "(unchanged)"))
    return "\n".join(lines)
