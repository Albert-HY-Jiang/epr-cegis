"""Single-round agreement with static intersecting quorums."""
import z3
from .base import Protocol, Transition


class Consensus(Protocol):
    name = "consensus"

    def __init__(self):
        self.sorts = {s: z3.DeclareSort(s) for s in ("Node", "Value", "Quorum")}
        self.relations = {}
        for name, args in [("member", ["Node", "Quorum"]),
                           ("vote", ["Node", "Value"]),
                           ("decide", ["Quorum", "Value"])]:
            sig = [self.sorts[s] for s in args] + [z3.BoolSort()]
            pre = z3.Function(name, *sig)
            post = pre if name == "member" else z3.Function(name + "_post", *sig)
            self.relations[name] = (args, pre, post)

    def axioms(self):
        q, r = z3.Consts("Q R", self.sorts["Quorum"])
        n = z3.Const("N", self.sorts["Node"])
        member = self.relations["member"][1]
        return [z3.ForAll([q, r], z3.Exists([n], z3.And(member(n, q), member(n, r))))]

    def init(self):
        n = z3.Const("N", self.sorts["Node"])
        q = z3.Const("Q", self.sorts["Quorum"])
        v = z3.Const("V", self.sorts["Value"])
        vote, decide = (self.relations[k][1] for k in ("vote", "decide"))
        return z3.And(z3.ForAll([n, v], z3.Not(vote(n, v))),
                      z3.ForAll([q, v], z3.Not(decide(q, v))))

    def transitions(self):
        n, N = z3.Consts("n N", self.sorts["Node"])
        v, V = z3.Consts("v V", self.sorts["Value"])
        q, Q = z3.Consts("q Q", self.sorts["Quorum"])
        member = self.relations["member"][1]
        _, vote, vp = self.relations["vote"]
        _, decide, dp = self.relations["decide"]
        return [
            Transition("Vote", [("n", n.sort()), ("v", v.sort())], z3.And(
                z3.ForAll([V], z3.Not(vote(n, V))),
                z3.ForAll([N, V], vp(N, V) == z3.Or(vote(N, V), z3.And(N == n, V == v))),
                z3.ForAll([Q, V], dp(Q, V) == decide(Q, V)))),
            Transition("Decide", [("q", q.sort()), ("v", v.sort())], z3.And(
                z3.ForAll([N], z3.Implies(member(N, q), vote(N, v))),
                z3.ForAll([Q, V], dp(Q, V) == z3.Or(decide(Q, V), z3.And(Q == q, V == v))),
                z3.ForAll([N, V], vp(N, V) == vote(N, V)))),
        ]

    def safety(self):
        return ("forall Q:Quorum, R:Quorum, V:Value, W:Value. "
                "(decide(Q,V) and decide(R,W)) => V == W")

    def ground_truth_invariants(self):
        return [
            "forall N:Node, V:Value, W:Value. (vote(N,V) and vote(N,W)) => V == W",
            "forall N:Node, Q:Quorum, V:Value. (decide(Q,V) and member(N,Q)) => vote(N,V)",
        ]

    def description_for_llm(self):
        return """Nonempty sorts Node, Value, Quorum. Static member(Node,Quorum).
Every two quorums, including identical ones, have a common member.
Initially vote(Node,Value) and decide(Quorum,Value) are empty.
Vote(n,v) adds vote(n,v) if n has no vote for any value.
Decide(q,v) adds decide(q,v) if every member of q voted for v.
All other tuples stay unchanged. Safety: """ + self.safety()
