# Neuro-symbolic CEGIS for EPR

Milestone 1 checks universally quantified relational invariants for a Lock Server.
No API credentials, Dafny or standalone Z3 executable are needed.

## Reproduce on Windows

From the directory containing this README, use PowerShell. Skip environment
creation if the project environment already exists.

    py -3.13 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
    .\.venv\Scripts\python.exe -m pip check
    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\python.exe demo.py

The Windows snapshot uses Python 3.13.5, pytest 9.2.0 and z3-solver 5.5.0.0.
The lock file pins installed packages for this environment. It does not pin
Python itself or wheel hashes. requirements.txt lists unpinned direct dependencies.
The logs under validation/ describe the original Linux sandbox only.

## Acceptance cases

The local suite has 32 tests. The demo exits unsuccessfully on unexpected outcomes.
Model element names and domain sizes may vary. Compare the logical facts.

| Input | Expected result | Checks |
| --- | --- | --- |
| Safety and link(C,S) implies not semaphore(S) | verified | 6 |
| Safety alone | failed on connect, consecution | 2 |
| Add forall S:Server. not semaphore(S) | failed at initiation | 2 |

For example, a safety-only CTI can have link(A,X) and semaphore(X) true.
After connect(B,X) with B distinct from A, both clients hold X and semaphore(X)
is false. This witnesses a failure of induction. Reachability was never assumed.
The false strengthening instead fails in an initial state with every server
available and no links. It has no post-state.

## Verification semantics

The verifier includes safety automatically. For each conjunct J of the full
invariant I it checks Init AND NOT J, then for each transition T checks
I AND T AND NOT J' for every J. All initiation checks precede consecution.
Axioms are included exactly as supplied in every query. Transition parameters
are free constants whose values can be read from a satisfying model.

Only UNSAT on every query yields verified. The first SAT yields failed and
a finite witness. Proof queries have no fixed domain bound. The extractor
enumerates true relation tuples over model domains, completing omitted sorts
as needed. Unknown results stop checking without a CTI. An explicit timeout
reason yields timeout, other reasons yield unknown. The reason is retained.
The default 5000 ms limit applies to each solver check individually.

See [the language and evaluation notes](LANGUAGE.md) for the syntax,
translation tests and proposed feedback comparison.
