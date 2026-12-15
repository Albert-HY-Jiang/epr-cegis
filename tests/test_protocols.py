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
