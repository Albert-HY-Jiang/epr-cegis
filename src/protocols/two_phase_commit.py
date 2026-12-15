"""Single-transaction safety abstraction. See docs/two-phase-commit.md."""
import z3
from .base import Protocol, Transition


class TwoPhaseCommit(Protocol):
    name = "two_phase_commit"

    def __init__(self):
        self.participant = z3.DeclareSort("Participant")
        self.sorts = {"Participant": self.participant}
        self.relations = {}
        for name in "PCAKB":
            args = ["Participant"] if name in "PCA" else []
            signature = [self.sorts[a] for a in args] + [z3.BoolSort()]
            self.relations[name] = (args, z3.Function(name, *signature),
                                    z3.Function(name + "_post", *signature))

    def init(self):
        y = z3.Const("y", self.participant)
        return z3.And(*[z3.ForAll([y], z3.Not(f(y))) if args else z3.Not(f())
                        for args, f, _ in self.relations.values()])

    def transitions(self):
        x, y = z3.Consts("x y", self.participant)
        p, c, a, k, b = (self.relations[n][1] for n in "PCAKB")
        working = z3.And(z3.Not(p(x)), z3.Not(a(x)))
        undecided = z3.And(z3.Not(k()), z3.Not(b()))
        pending = z3.And(z3.Not(c(x)), z3.Not(a(x)))

        def action(name, guard, target):
            # Add one fact and frame every other tuple, including other participants.
            clauses = [guard]
            for key, (args, pre, post) in self.relations.items():
                if args:
                    rhs = z3.Or(pre(y), y == x) if key == target else pre(y)
                    clauses.append(z3.ForAll([y], post(y) == rhs))
                else:
                    clauses.append(post() if key == target else post() == pre())
            params = [("x", self.participant)] if self.relations[target][0] else []
            return Transition(name, params, z3.And(*clauses))

        return [
            action("Prepare", working, "P"),
            action("Reject", working, "A"),
            action("DecideCommit", z3.And(undecided, z3.ForAll([y], p(y))), "K"),
            action("DecideAbort", undecided, "B"),
            action("ReceiveCommit", z3.And(k(), p(x), pending), "C"),
            action("ReceiveAbort", z3.And(b(), pending), "A"),
        ]

    def safety(self):
        return "forall X:Participant, Y:Participant. not (C(X) and A(Y))"

    def ground_truth_invariants(self):
        return ["not (K and B)", "forall X:Participant. C(X) => K",
                "forall X:Participant. K => P(X)",
                "forall X:Participant. A(X) => (B or not P(X))"]

    def description_for_llm(self):
        return """One nonempty sort Participant. Initially all facts are false.
P(x) records a yes vote, C(x) commit, A(x) abort. Flags K and B record
coordinator commit and abort. Each step only adds its stated fact.
If neither P(x) nor A(x), x can add P(x) or A(x).
If neither K nor B, the coordinator can add B, or add K if all voted yes.
If neither A(x) nor C(x), x can add C(x) when K and P(x), or A(x) when B.
Safety: """ + self.safety()
