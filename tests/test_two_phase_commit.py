"""Bounded forward simulation of a hand transcription of TwoPhase.tla."""
import z3
from src.protocols.two_phase_commit import TwoPhaseCommit
from src.verifier import verify


def test_agreement():
    p = TwoPhaseCommit()
    result = verify(p, p.ground_truth_invariants())
    assert (result.status, result.checks) == ("verified", 35)
    bad = verify(p, ["K"])
    assert bad.failure_type == "initiation" and bad.cti is not None
    witness = verify(p, []).cti
    assert witness.failure_type == "consecution"
    assert set(witness.post_state["C"]) and set(witness.post_state["A"])


def successors(state):
    # RM states, TM state, Prepared messages sent, Prepared messages received.
    # Decision messages are emitted atomically with the corresponding TM state.
    rms, tm, sent, received = state
    if tm == "init":
        yield "DecideAbort", None, (rms, "aborted", sent, received)
        if len(received) == len(rms):
            yield "DecideCommit", None, (rms, "committed", sent, received)
        for i in sent:
            yield "TMRcvPrepared", i, (rms, tm, sent, received | {i})
    for i, local in enumerate(rms):
        def update(value):
            return rms[:i] + (value,) + rms[i+1:]
        if local == "working":
            yield "Prepare", i, (update("prepared"), tm, sent | {i}, received)
            yield "Reject", i, (update("aborted"), tm, sent, received)
        if tm != "init":
            name = "ReceiveCommit" if tm == "committed" else "ReceiveAbort"
            yield name, i, (update(tm), tm, sent, received)


def test_two_participant_projection():
    p = TwoPhaseCommit()
    nodes = z3.Consts("u v", p.participant)
    x = z3.Const("x", p.participant)
    solver = z3.Solver()
    solver.set(timeout=5000)
    solver.add(z3.Distinct(*nodes), z3.ForAll([x], z3.Or(*[x == n for n in nodes])))
    steps = {t.name: t.formula for t in p.transitions()}

    def project(state):
        rms, tm, sent, _ = state
        return {"P": [i in sent for i in range(2)],
                "C": [s == "committed" for s in rms],
                "A": [s == "aborted" for s in rms],
                "K": tm == "committed", "B": tm == "aborted"}

    def encode(state, index):
        for name, value in project(state).items():
            f = p.relations[name][index]
            if isinstance(value, list):
                for node, bit in zip(nodes, value):
                    yield f(node) == bit
            else:
                yield f() == value

    start = (("working", "working"), "init", frozenset(), frozenset())
    assert solver.check(p.init(), *encode(start, 1)) == z3.sat
    todo, seen = [start], {start}
    edges = stutters = 0
    while todo:
        state = todo.pop()
        for name, i, after in successors(state):
            edges += 1
            if after not in seen:
                seen.add(after)
                todo.append(after)
            if project(state) == project(after):
                stutters += 1
                continue
            args = [] if i is None else [x == nodes[i]]
            assert solver.check(steps[name], *args, *encode(state, 1),
                                *encode(after, 2)) == z3.sat, (state, name, after)
    for outcome in ("committed", "aborted"):
        assert any(rms == (outcome, outcome) for rms, *_ in seen)
    print(f"{len(seen)} states, {edges} action instances, {stutters} projected stutters")
