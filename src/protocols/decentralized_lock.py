"""Single-token decentralized lock with persistent epoch-tagged messages."""
import z3
from .base import Protocol, Transition


class DecentralizedLock(Protocol):
    name = "decentralized_lock"

    def __init__(self):
        self.node = z3.DeclareSort("Node")
        self.epoch = z3.DeclareSort("Epoch")
        self.sorts = {"Node": self.node, "Epoch": self.epoch}
        self.zero = z3.Const("zero", self.epoch)
        self.n0 = z3.Const("n0", self.node)
        self.relations = {}
        for name, args in [("le", ["Epoch", "Epoch"]), ("held", ["Node"]),
                           ("ep", ["Node", "Epoch"]), ("transfer", ["Epoch", "Node"])]:
            sig = [self.sorts[a] for a in args] + [z3.BoolSort()]
            pre = z3.Function(name, *sig)
            post = pre if name == "le" else z3.Function(name + "_post", *sig)
            self.relations[name] = (args, pre, post)

    def axioms(self):
        le = self.relations["le"][1]
        a, b, c = z3.Consts("a b c", self.epoch)
        return [
            z3.ForAll([a], le(a, a)),
            z3.ForAll([a, b, c], z3.Implies(z3.And(le(a,b), le(b,c)), le(a,c))),
            z3.ForAll([a, b], z3.Implies(z3.And(le(a,b), le(b,a)), a == b)),
            z3.ForAll([a, b], z3.Or(le(a,b), le(b,a))),
            z3.ForAll([a], le(self.zero, a)),
        ]

    def init(self):
        n, e = z3.Const("N", self.node), z3.Const("E", self.epoch)
        held, ep, transfer = (self.relations[k][1] for k in ("held", "ep", "transfer"))
        return z3.And(z3.ForAll([n], held(n) == (n == self.n0)),
                      z3.ForAll([n,e], ep(n,e) == (e == self.zero)),
                      z3.ForAll([e,n], z3.Not(transfer(e,n))))

    def transitions(self):
        n1, n2, n, x = z3.Consts("n1 n2 n X", self.node)
        e, old, y = z3.Consts("e old Y", self.epoch)
        le = self.relations["le"][1]
        _, h, hp = self.relations["held"]
        _, p, pp = self.relations["ep"]
        _, t, tp = self.relations["transfer"]

        def newer(actor):
            # A positive existential guard, with no universal dependency.
            return z3.Exists([old], z3.And(p(actor, old), le(old, e), old != e))

        return [
            Transition("grant", [("n1", self.node), ("n2", self.node), ("e", self.epoch)],
                       z3.And(h(n1), newer(n1),
                              z3.ForAll([x], hp(x) == z3.And(h(x), x != n1)),
                              z3.ForAll([x,y], pp(x,y) == p(x,y)),
                              z3.ForAll([y,x], tp(y,x) == z3.Or(t(y,x), z3.And(y == e, x == n2))))),
            Transition("accept", [("n", self.node), ("e", self.epoch)],
                       z3.And(t(e,n), newer(n),
                              z3.ForAll([x], hp(x) == z3.Or(h(x), x == n)),
                              z3.ForAll([x,y], pp(x,y) == z3.If(x == n, y == e, p(x,y))),
                              z3.ForAll([y,x], tp(y,x) == t(y,x)))),
        ]

    def safety(self):
        return "forall N1:Node, N2:Node. (held(N1) and held(N2)) => N1 == N2"

    def ground_truth_invariants(self):
        return [
            "forall N:Node, A:Epoch, B:Epoch. (ep(N,A) and ep(N,B)) => A == B",
            "forall M:Node, N:Node, E:Epoch. (transfer(E,M) and transfer(E,N)) => M == N",
            "forall M:Node, N:Node, A:Epoch, E:Epoch. (held(M) and ep(M,A) and transfer(E,N)) => le(E,A)",
            "forall M:Node, N:Node, A:Epoch, E:Epoch. (held(M) and transfer(E,N) and ep(N,A)) => le(E,A)",
            "forall M:Node, N:Node, A:Epoch, E:Epoch, F:Epoch. "
            "(transfer(E,N) and ep(N,A) and not le(E,A) and transfer(F,M)) => le(F,E)",
        ]

    def description_for_llm(self):
        return """Static le is a total order with least epoch zero. Initially exactly one
node holds the lock, every node has epoch zero and no transfers exist.
held(n) means n holds the lock. ep(n,a) records the current epoch a.
grant(n1,n2,e) requires held(n1) and ep(n1,a) for some a strictly below e.
It clears held(n1) and adds transfer(e,n2).
accept(n,e) requires transfer(e,n) and ep(n,a) for some a strictly below e.
It sets held(n) and replaces n's epoch by e. Messages persist.
All other tuples stay unchanged. Use only declared relations and bound variables.
Safety: """ + self.safety()
