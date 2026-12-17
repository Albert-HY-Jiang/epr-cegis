import pytest
import z3
from src.dsl import DSLParseError, parse_formula
from src.protocols.lock_server import LockServer


@pytest.fixture
def protocol():
    p = LockServer()
    p.relations['Flag'] = ([], z3.Function('Flag', z3.BoolSort()), z3.Function('Flag_post', z3.BoolSort()))
    return p


@pytest.mark.parametrize('state', ['pre', 'post'])
@pytest.mark.parametrize('formula', [
    'forall C:Client, S:Server. link(C,S) => not semaphore(S)',
    'forall C:Client, D:Client. C == D or C != D',
    'forall S:Server. semaphore(S) <=> (Flag and not Flag())',
    'Flag', 'Flag()', 'not Flag or Flag and Flag => Flag <=> Flag',
])
def test_valid(protocol, state, formula):
    assert z3.is_bool(parse_formula(formula, protocol, state))


def test_state_selection(protocol):
    for state, index in [('pre', 1), ('post', 2)]:
        parsed = parse_formula('forall S:Server. semaphore(S)', protocol, state)
        assert parsed.body().decl().eq(protocol.relations['semaphore'][index])
        assert parse_formula('Flag()', protocol, state).decl().eq(protocol.relations['Flag'][index])


def test_precedence(protocol):
    a = protocol.relations['Flag'][1]()
    # Use independent flag symbols to distinguish alternative parses.
    for name in ['B', 'C', 'D']:
        protocol.relations[name] = ([], z3.Function(name, z3.BoolSort()), z3.Function(name+'_post', z3.BoolSort()))
    b, c, d = (protocol.relations[n][1]() for n in ['B', 'C', 'D'])
    expected = z3.Implies(z3.Or(z3.Not(a), z3.And(b,c)), z3.Implies(d,a))
    solver = z3.Solver()
    solver.add(parse_formula('not Flag or B and C => D => Flag', protocol) != expected)
    assert solver.check() == z3.unsat


@pytest.mark.parametrize('formula,message', [
    ('exists S:Server. semaphore(S)', 'This universal invariant language does not support exists'),
    ('forall S:Server. mystery(S)', 'Unknown relation'),
    ('forall C:Client. semaphore(C)', 'Sort mismatch'),
    ('forall C:Client, S:Server. C == S', 'Sort mismatch'),
    ('forall S:Server. link(S)', 'Wrong arity'),
    ('forall S:Server. link(C,S)', 'Unbound variable'),
    ('forall S:Ghost. semaphore(S)', 'Unknown sort'),
    ('forall S:Server, S:Server. semaphore(S)', 'Duplicate quantified variable'),
    ('Flag() trailing', 'Unexpected trailing token'),
    ('Flag() ; import os', 'Unexpected character'),
    ('Flag(Unknown)', 'Wrong arity'),
])
def test_invalid(protocol, formula, message):
    with pytest.raises(DSLParseError, match=message):
        parse_formula(formula, protocol)


@pytest.mark.parametrize('state,index', [('pre', 1), ('post', 2)])
def test_translation_against_direct_z3(protocol, state, index):
    c, d = z3.Consts('a b', protocol.sorts['Client'])
    s = z3.Const('server', protocol.sorts['Server'])
    link = protocol.relations['link'][index]
    free = protocol.relations['semaphore'][index]
    safety = z3.ForAll([c, d, s], z3.Implies(z3.And(link(c, s), link(d, s)), c == d))
    extra = z3.ForAll([c, s], z3.Implies(link(c, s), z3.Not(free(s))))
    for text, reference in [(protocol.safety(), safety),
                            (protocol.ground_truth_invariants()[0], extra)]:
        solver = z3.Solver()
        solver.set(timeout=5000)
        solver.add(z3.Xor(parse_formula(text, protocol, state), reference))
        assert solver.check() == z3.unsat, text


@pytest.mark.parametrize("state", ["pre", "post"])
def test_literal_and_scoped_forall(protocol, state):
    def parse(text):
        return parse_formula(text, protocol, state)

    assert z3.is_true(parse("true"))
    assert z3.is_false(parse("false"))
    pairs = [
        ("Flag => false", "not Flag"),
        ("forall S:Server. semaphore(S) => (forall C:Client. link(C,S) => false)",
         "forall S:Server, C:Client. semaphore(S) => not link(C,S)"),
    ]
    for left, right in pairs:
        solver = z3.Solver()
        solver.add(z3.Xor(parse(left), parse(right)))
        assert solver.check() == z3.unsat


@pytest.mark.parametrize("text", [
    "forall false:Client. true", "forall S:Server. semaphore(true)",
    "not (forall S:Server. semaphore(S))",
    "(forall S:Server. semaphore(S)) => Flag",
    "Flag <=> (forall S:Server. semaphore(S))",
    "forall S:Server. (forall S:Client. true)",
    "(forall S:Server. semaphore(S)) and semaphore(S)",
    "forall S:Server. semaphore(Undeclared)",
])
def test_reject_unsafe_scope_or_literal(protocol, text):
    with pytest.raises(DSLParseError):
        parse_formula(text, protocol)
