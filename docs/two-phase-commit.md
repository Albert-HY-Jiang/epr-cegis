# Two-phase commit benchmark, draft for review

Scope: one transaction, one coordinator, a fixed nonempty uninterpreted
Participant sort of arbitrary size. This is a safety abstraction inspired by
[Gray and Lamport](https://www.microsoft.com/en-us/research/publication/consensus-on-transaction-commit/).
It omits explicit message queues, crashes, recovery, fairness and termination.
A participant may remain prepared indefinitely. Decisions are persistent
broadcasts that participants may observe independently.

## State and transitions

P(x) records that x has voted yes at some point. C(x) and A(x) record
participant commit and abort respectively. K and B are zero-argument
coordinator flags for commit and abort. Initially every predicate is false.
Exactly one enabled action occurs per step. Only the specified facts become
true. All other tuples and flags keep their values.

| Action | Guard | Set true |
| --- | --- | --- |
| Prepare(x) | !P(x) and !A(x) | P(x) |
| Reject(x) | !P(x) and !A(x) | A(x) |
| DecideCommit | !K and !B and (forall x. P(x)) | K |
| DecideAbort | !K and !B | B |
| ReceiveCommit(x) | K and P(x) and !A(x) and !C(x) | C(x) |
| ReceiveAbort(x) | B and !C(x) and !A(x) | A(x) |

Abort is discretionary before a coordinator decision. A participant unaware
of an abort may still prepare. For example, Prepare(t) sets P'(x) iff
P(x) or x=t for every x. Reject records a local abort before a yes vote.

## Target and proposed reference proof

Agreement includes x=y. No committed participant may coexist with an
aborted participant. Supply this safety clause automatically.

    forall X:Participant, Y:Participant. not (C(X) and A(Y))

Proposed auxiliary clauses for the verifier only, withheld from prompts:

    not (K and B)
    forall X:Participant. C(X) => K
    forall X:Participant. K => P(X)
    forall X:Participant. A(X) => (B or not P(X))

Proof sketch: coordinator decisions exclude one another. Commit requires
all votes and votes persist. Local rejection prevents a later vote, while
delivered abort requires B. Thus C(x) implies K, all votes and no B,
which rules out A(y). Check initiation and preservation separately for
each of five clauses across six actions, giving 35 queries.

## Acceptance plan for the implementation step

- Check all 35 queries are UNSAT, without bounding the participant count.
- Demonstrate a safety-only CTI. For distinct a,b take K, P(a), P(b),
  A(b) true and all remaining facts false. ReceiveCommit(a) violates
  agreement. This pre-state violates the last auxiliary clause.
- Check both a reachable commit trace and a reachable abort trace so that
  disabling decisions cannot silently pass the agreement test.
- Reject a false initial claim such as K. Test frame conditions, including
  preservation of votes after a commit. Do not require fixed Z3 element names.

These are predictions pending implementation and solver validation.
