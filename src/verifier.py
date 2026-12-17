"""Check universal invariant conjuncts using unbounded EPR solver queries."""
from dataclasses import dataclass, field
from itertools import product
from typing import Literal
import z3
from time import perf_counter
from .dsl import parse_formula
from .protocols.base import Protocol, Transition


@dataclass
class CTI:
    failure_type: Literal['initiation', 'consecution']
    violated_conjunct: str
    universe: dict[str, list[str]]
    pre_state: dict[str, list[tuple[str, ...]]]
    post_state: dict[str, list[tuple[str, ...]]] | None = None
    transition_name: str | None = None
    transition_params: dict[str, str] = field(default_factory=dict)

    def format_readable(self) -> str:
        lines = [f'Failure: {self.failure_type}', f'Violated conjunct: {self.violated_conjunct}']
        if self.transition_name is not None:
            args = ', '.join(f'{k}={v}' for k, v in self.transition_params.items())
            lines.append(f'Transition: {self.transition_name}({args})')
        lines.append('Universe:')
        for sort, values in self.universe.items():
            lines.append(f'  {sort}: {{{", ".join(values)}}}')
        for title, state in [('Pre-state', self.pre_state), ('Post-state', self.post_state)]:
            if state is None:
                continue
            lines.append(f'{title} (true tuples only; all others false):')
            for name, tuples in state.items():
                values = ', '.join(f'{name}({", ".join(t)})' for t in tuples)
                lines.append(f'  {name}: {values or "(none)"}')
        return '\n'.join(lines)


@dataclass
class VerificationResult:
    status: Literal['verified', 'failed', 'timeout', 'unknown']
    cti: CTI | None = None
    reason: str | None = None
    checks: int = 0
    z3_ms: float = 0.0
    failure_type: str | None = None
    transition_name: str | None = None
    violated_conjunct: str | None = None


def _extract_cti(protocol: Protocol, model: z3.ModelRef, conjunct: str,
                 transition: Transition | None = None) -> CTI:
    # Complete otherwise unconstrained sorts and constants before enumerating.
    params = {name: model.eval(z3.Const(name, sort), model_completion=True)
              for name, sort in (transition.params if transition else [])}
    domains = {}
    for name, sort in protocol.sorts.items():
        universe = model.get_universe(sort)
        if universe is None or len(universe) == 0:
            # An omitted uninterpreted sort can be interpreted as a singleton.
            witness = model.eval(z3.FreshConst(sort, prefix='cti_witness'), model_completion=True)
            universe = model.get_universe(sort)
            if universe is None or len(universe) == 0:
                universe = [witness]
        values = list(universe)
        # Include completed parameter values in case the sort was omitted.
        for value in params.values():
            if value.sort() == sort and not any(value.eq(v) for v in values):
                values.append(value)
        domains[name] = sorted(values, key=str)

    def state(index):
        result = {}
        for name, (arg_sorts, pre, post) in protocol.relations.items():
            decl = pre if index == 0 else post
            result[name] = [tuple(map(str, args))
                            for args in product(*(domains[s] for s in arg_sorts))
                            if z3.is_true(model.eval(decl(*args), model_completion=True))]
        return result

    return CTI(failure_type='consecution' if transition else 'initiation',
               violated_conjunct=conjunct,
               universe={name: list(map(str, values)) for name, values in domains.items()},
               pre_state=state(0), post_state=state(1) if transition else None,
               transition_name=transition.name if transition else None,
               transition_params={name: str(value) for name, value in params.items()})


def verify(protocol: Protocol, strengthening: list[str], timeout_ms: int = 5000) -> VerificationResult:
    """Return first failed obligation, or timeout/unknown/verified. DSL errors propagate."""
    if timeout_ms <= 0:
        raise ValueError('timeout_ms must be positive')
    texts = [protocol.safety(), *strengthening]
    pre = [parse_formula(text, protocol, 'pre') for text in texts]
    post = [parse_formula(text, protocol, 'post') for text in texts]
    axioms = protocol.axioms()
    checks = 0
    z3_ms = 0.0

    def check(formulas, text, transition=None):
        nonlocal checks, z3_ms
        solver = z3.Solver()
        solver.set(timeout=timeout_ms)
        solver.add(*axioms, *formulas)
        checks += 1
        start = perf_counter()
        status = solver.check()
        z3_ms += (perf_counter() - start) * 1000
        metadata = dict(checks=checks, z3_ms=z3_ms, failure_type='consecution' if transition else 'initiation',
                        transition_name=transition.name if transition else None, violated_conjunct=text)
        if status == z3.unknown:
            reason = solver.reason_unknown()
            outcome = 'timeout' if reason.strip().lower() == 'timeout' else 'unknown'
            return VerificationResult(status=outcome, reason=reason, **metadata)
        if status == z3.sat:
            return VerificationResult(status='failed', cti=_extract_cti(protocol, solver.model(), text, transition), **metadata)
        return None

    initial = protocol.init()
    for text, clause in zip(texts, pre):
        result = check([initial, z3.Not(clause)], text)
        if result is not None:
            return result
    invariant = z3.And(*pre)
    for transition in protocol.transitions():
        for text, clause in zip(texts, post):
            result = check([invariant, transition.formula, z3.Not(clause)], text, transition)
            if result is not None:
                return result
    return VerificationResult(status='verified', checks=checks, z3_ms=z3_ms)
