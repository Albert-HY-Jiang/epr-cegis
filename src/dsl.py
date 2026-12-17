"""Restricted universal relational FOL. No Python evaluation or implicit variables."""
import re
import z3
from .protocols.base import Protocol


class DSLParseError(ValueError):
    pass


_TOKEN = re.compile(r'<=>|=>|==|!=|[A-Za-z_][A-Za-z_0-9]*|[(),:.]')
_ID = re.compile(r'[A-Za-z_][A-Za-z_0-9]*\Z')
_RESERVED = {'forall', 'exists', 'not', 'and', 'or', 'true', 'false'}


def _tokenize(text: str) -> list[str]:
    tokens = []
    i = 0
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        match = _TOKEN.match(text, i)
        if not match:
            raise DSLParseError(f'Unexpected character {text[i]!r} at offset {i}')
        token = match.group()
        if token == 'exists':
            raise DSLParseError('This universal invariant language does not support exists')
        tokens.append(token)
        i = match.end()
    return tokens


class _Parser:
    def __init__(self, text, protocol, state):
        self.tokens = _tokenize(text)
        self.i = 0
        self.protocol = protocol
        self.state = state
        self.variables = {}

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def accept(self, token):
        if self.peek() == token:
            self.i += 1
            return True
        return False

    def expect(self, token):
        if not self.accept(token):
            raise DSLParseError(f'Expected {token!r}, got {self.peek()!r}')

    def identifier(self):
        token = self.peek()
        if token is None or not _ID.fullmatch(token) or token in _RESERVED:
            raise DSLParseError(f'Expected identifier, got {token!r}')
        self.i += 1
        return token

    def parse(self):
        expr = self.quantified()
        if self.peek() is not None:
            raise DSLParseError(f'Unexpected trailing token {self.peek()!r}')
        if "forall" in self.tokens[1:]:
            self.validate_scope(expr)
        return expr

    def validate_scope(self, expr):
        # Nested universals must remain universal when moved to the front.
        # Negation, implication antecedents and equivalence can reverse polarity.
        pending = [(expr, True)]
        while pending:
            term, allowed = pending.pop()
            if z3.is_quantifier(term):
                if not allowed:
                    raise DSLParseError('Nested forall unsupported under not, <=> or an implication antecedent')
                pending.append((term.body(), True))
            elif z3.is_implies(term):
                pending.extend([(term.arg(0), False), (term.arg(1), allowed)])
            else:
                child_allowed = allowed and (z3.is_and(term) or z3.is_or(term))
                pending.extend((child, child_allowed) for child in term.children())

    def quantified(self):
        if not self.accept('forall'):
            return self.iff()
        outer = self.variables
        self.variables = outer.copy()
        bound = []
        try:
            while True:
                name = self.identifier()
                self.expect(':')
                sort = self.identifier()
                if sort not in self.protocol.sorts:
                    raise DSLParseError(f'Unknown sort {sort!r}; expected one of {list(self.protocol.sorts)}')
                if name in self.variables:
                    raise DSLParseError(f'Duplicate quantified variable {name!r}')
                self.variables[name] = z3.Const(name, self.protocol.sorts[sort])
                bound.append(self.variables[name])
                if not self.accept(','):
                    break
            self.expect('.')
            return z3.ForAll(bound, self.iff())
        finally:
            self.variables = outer

    def iff(self):
        left = self.implies()
        while self.accept('<=>'):
            left = left == self.implies()
        return left

    def implies(self):
        left = self.disjunction()
        return z3.Implies(left, self.implies()) if self.accept('=>') else left

    def disjunction(self):
        parts = [self.conjunction()]
        while self.accept('or'):
            parts.append(self.conjunction())
        return z3.Or(*parts) if len(parts) > 1 else parts[0]

    def conjunction(self):
        parts = [self.negation()]
        while self.accept('and'):
            parts.append(self.negation())
        return z3.And(*parts) if len(parts) > 1 else parts[0]

    def negation(self):
        if self.accept('not'):
            return z3.Not(self.negation())
        if self.accept('('):
            expr = self.quantified()
            self.expect(')')
            return expr
        return self.atom()

    def variable(self, name):
        if name not in self.variables:
            raise DSLParseError(f'Unbound variable {name!r}; declare it in the leading forall')
        return self.variables[name]

    def atom(self):
        if self.peek() in ('true', 'false'):
            self.i += 1
            return z3.BoolVal(self.tokens[self.i - 1] == 'true')
        name = self.identifier()
        op = self.peek()
        if op in ('==', '!='):
            self.i += 1
            left, right = self.variable(name), self.variable(self.identifier())
            if left.sort() != right.sort():
                raise DSLParseError(f'Sort mismatch in equality: {left.sort()} versus {right.sort()}')
            return left == right if op == '==' else left != right
        if name not in self.protocol.relations:
            raise DSLParseError(f'Unknown relation {name!r}; expected one of {list(self.protocol.relations)}')
        arg_sorts, pre, post = self.protocol.relations[name]
        args = []
        if self.accept('('):
            if not self.accept(')'):
                args.append(self.identifier())
                while self.accept(','):
                    args.append(self.identifier())
                self.expect(')')
        if len(args) != len(arg_sorts):
            raise DSLParseError(f'Wrong arity for {name}: expected {len(arg_sorts)}, got {len(args)}')
        values = []
        for i, (arg, expected) in enumerate(zip(args, arg_sorts), 1):
            value = self.variable(arg)
            if value.sort() != self.protocol.sorts[expected]:
                raise DSLParseError(f'Sort mismatch for {name} argument {i}: expected {expected}, got {value.sort()} ({arg})')
            values.append(value)
        return (pre if self.state == 'pre' else post)(*values)


def parse_formula(text: str, protocol: Protocol, state: str = 'pre') -> z3.ExprRef:
    if state not in ('pre', 'post'):
        raise DSLParseError(f'Unknown state {state!r}; use pre or post')
    try:
        return _Parser(text, protocol, state).parse()
    except RecursionError as exc:
        raise DSLParseError('Formula nesting is too deep') from exc
