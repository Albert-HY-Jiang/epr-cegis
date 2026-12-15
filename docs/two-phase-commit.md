# Two-phase commit benchmark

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

## Evidence and scope

Run `python -m pytest -qs tests/test_two_phase_commit.py` in the project environment.
The strengthened model passed all 35 unbounded checks. Safety alone first
fails at Reject: agreement permits a committed participant without a recorded
yes vote. The Reject guard permits that participant to abort. C implies K
and K implies P exclude this unreachable state. The ReceiveCommit example
above is another possible witness when that action is checked separately.

Reference: [TwoPhase.tla](https://github.com/tlaplus/Examples/blob/master/specifications/transaction_commit/TwoPhase.tla),
especially TPInit and the seven actions in TPNext. The test transcribes these
actions in Python, representing persistent Commit/Abort messages by the TM
decision that emits them atomically. P tracks sent Prepared messages even
after abort. C and A project RM states. K and B project TM decisions.
TMRcvPrepared changes only the hidden receipt set. TMCommit requires all
receipts, hence all sends, while DecideCommit requires only all sends.
Repeated delivery with no visible change is a stutter. The reference receives
decisions without our pending guard, so coverage of changing receives matters.

For two participants the test explores 56 reachable reference states and 153
enabled action instances. 56 project to stutters. For the other 97 it checks
the corresponding abstract step with both endpoint valuations fixed and an
exact two-element domain. Both unanimous outcomes occur. This is one-way
bounded evidence using a manual transcription, not a TLC or TLAPS run.
A general transfer theorem still needs initial-state correspondence, step
simulation up to stuttering, and preservation of agreement for arbitrary
participant sets. The unbounded proof applies to the Python model alone.
