import pytest
import z3
from src.protocols.lock_server import LockServer
from src.verifier import verify


def test_ground_truth_verified():
    p = LockServer()
    result = verify(p, p.ground_truth_invariants())
    assert result.status == 'verified', result
    assert result.checks == 6
    assert result.cti is None


def test_safety_alone_connect_cti():
    p = LockServer()
    result = verify(p, [])
    assert result.status == 'failed', result
    cti = result.cti
    assert cti.failure_type == 'consecution'
    assert cti.transition_name == 'connect'
    assert cti.violated_conjunct == p.safety()
    c, s = cti.transition_params['c'], cti.transition_params['s']
    assert c in cti.universe['Client'] and s in cti.universe['Server']
    assert (s,) in cti.pre_state['semaphore']
    assert any(server == s and client != c for client, server in cti.pre_state['link'])
    assert (c, s) in cti.post_state['link']
    assert len({client for client, server in cti.post_state['link'] if server == s}) >= 2
    assert (s,) not in cti.post_state['semaphore']
    assert 'connect' in cti.format_readable() and 'Pre-state' in cti.format_readable()


def test_false_strengthening_fails_initiation():
    p = LockServer()
    clause = 'forall S:Server. not semaphore(S)'
    result = verify(p, [clause])
    assert result.status == 'failed', result
    cti = result.cti
    assert cti.failure_type == 'initiation'
    assert cti.violated_conjunct == clause
    assert cti.pre_state['semaphore']
    assert not cti.pre_state['link']
    assert cti.post_state is None
    assert 'initiation' in cti.format_readable()


@pytest.mark.parametrize('reason, expected', [('timeout', 'timeout'), ('incomplete', 'unknown')])
def test_unknown_reported(monkeypatch, reason, expected):
    class UnknownSolver:
        def set(self, **kwargs): pass
        def add(self, *args): pass
        def check(self): return z3.unknown
        def reason_unknown(self): return reason
    monkeypatch.setattr(z3, 'Solver', UnknownSolver)
    result = verify(LockServer(), [])
    assert result.status == expected
    assert result.reason == reason
    assert result.failure_type == 'initiation'
    assert result.cti is None


from src.protocols.decentralized_lock import DecentralizedLock


def test_epoch_lock_reference():
    p = DecentralizedLock()
    result = verify(p, p.ground_truth_invariants())
    assert result.status == "verified" and result.checks == 18 and result.cti is None


def test_epoch_lock_safety_only():
    p = DecentralizedLock()
    result = verify(p, [])
    assert result.status == "failed" and result.failure_type == "consecution"
    cti = result.cti
    assert cti.transition_name == "accept"
    assert cti.violated_conjunct == p.safety()
    assert len(cti.pre_state["held"]) == 1
    assert len(cti.post_state["held"]) == 2
    assert cti.pre_state["transfer"] == cti.post_state["transfer"]
    assert "Transition: accept" in cti.format_readable()

    # Even well-formed epochs permit a stale holder plus an enabled transfer
    # in a hypothetical pre-state satisfying only mutual exclusion.
    n, x = z3.Consts("n X", p.node)
    e, y = z3.Consts("e Y", p.epoch)
    _, held, after = p.relations["held"]
    ep = p.relations["ep"][1]
    t = p.relations["transfer"][1]
    solver = z3.Solver()
    solver.add(*p.axioms(), n != p.n0, e != p.zero,
               z3.ForAll([x], held(x) == (x == p.n0)),
               z3.ForAll([x, y], ep(x, y) == (y == p.zero)),
               z3.ForAll([x, y], t(y, x) == z3.And(x == n, y == e)),
               p.transitions()[1].formula, after(p.n0), after(n))
    assert solver.check() == z3.sat


def test_epoch_lock_two_step_handoff():
    p = DecentralizedLock()
    grant, accept = p.transitions()
    n1, n2, n = z3.Consts("n1 n2 n", p.node)
    e = z3.Const("e", p.epoch)
    # Connect grant's post-state and accept's pre-state through fresh symbols.
    left, right, middle = [], [], {}
    for name, (args, pre, post) in p.relations.items():
        if pre.eq(post):
            continue
        sorts = [p.sorts[a] for a in args]
        mid = z3.Function(name + "_mid", *sorts, z3.BoolSort())
        middle[name] = mid
        expr = mid(*(z3.Var(i, s) for i, s in enumerate(sorts)))
        left.append((post, expr))
        right.append((pre, expr))
    solver = z3.Solver()
    solver.set(timeout=5000)
    solver.add(*p.axioms(), p.init(), n1 == p.n0, n2 != n1, n == n2, e != p.zero,
               z3.substitute_funs(grant.formula, *left),
               z3.substitute_funs(accept.formula, *right))
    assert solver.check() == z3.sat
    held, ep, transfer = (p.relations[k][2] for k in ("held", "ep", "transfer"))
    expected = z3.And(z3.Not(middle["held"](n1)), middle["transfer"](e, n2),
                      held(n2), z3.Not(held(n1)), ep(n2, e), z3.Not(ep(n2, p.zero)),
                      transfer(e, n2))
    assert solver.check(z3.Not(expected)) == z3.unsat
    # A persisted message cannot be accepted again at the same epoch.
    old = z3.Const("prior", p.epoch)
    le = p.relations["le"][1]
    assert solver.check(z3.And(ep(n2, old), le(old, e), old != e)) == z3.unsat
