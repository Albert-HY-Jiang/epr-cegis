# Single-round quorum agreement

A small benchmark inspired by the quorum voting argument in
[Padon et al., Paxos Made EPR](https://www.wisdom.weizmann.ac.il/~padon/paxos-made-epr-oopsla17.pdf).
It omits rounds, proposers, recovery, validity and progress. Split votes can
block decisions. This is an original safety abstraction, not full Paxos.

Node, Value and Quorum are arbitrary nonempty sorts. Static membership
requires every pair of quorums to share a node, including a quorum with
itself. Initially votes and decisions are empty. Vote adds one vote for a
node with no prior vote. Decide adds a quorum/value pair if every member
has voted for that value. All other tuples persist.

Agreement says any two decisions have the same value. The supporting
clauses say a node votes for at most one value and every member of a
deciding quorum voted for its decision. For any two decisions the shared
member must have voted for both, so the values coincide. Neither clause
alone suffices in this proof. Safety alone can admit an unreachable
double vote, enabling Decide to break agreement.

## Logical scope

The general verifier uses forall Q,R exists N for intersection. This is
stratified (Quorum to Node), outside strict prenex EPR. The separate
test_strict_epr_obligations checks all nine queries without that axiom.
Negating the target universal clause gives fresh constant witnesses.
Only for Decide preserving agreement do we require one common node for
the two witness quorums. Every genuine counterexample would supply that
node by intersection. Thus UNSAT with just this necessary instance rules
out a genuine counterexample. All remaining quantifiers are universal,
with no positive-arity domain-valued functions. This reduction is specific
to the reference proof and need not suffice for arbitrary generated clauses.

Run python -m pytest tests/test_consensus.py -v in the project environment.
The trace test checks two four-step executions with singleton quorums.
Shared membership permits agreement. Disjoint membership permits conflict
when intersection is dropped. No population bound is used in induction.
