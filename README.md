# Neuro-symbolic CEGIS for EPR

Three benchmarks support offline Z3 verification and optional Gemini candidate generation. Offline tests require no credentials.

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

The demo covers Lock Server. The demo exits unsuccessfully on unexpected outcomes.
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

## Benchmarks and CEGIS

See [2PC](docs/two-phase-commit.md) and [quorum agreement](docs/consensus.md).
The general consensus verifier uses a quantified intersection axiom. The
strict EPR regression proof covers its reference clauses only.

Run from PowerShell with an existing GEMINI_API_KEY. Live calls can incur
charges. Supply environment variable names only, never key values on the
command line. A new process reads the selected key each time.

    .\.venv\Scripts\python.exe -m src.run_cegis
    .\.venv\Scripts\python.exe -m src.run_cegis --protocol two_phase_commit --mode cegis_binary --limit 3
    .\.venv\Scripts\python.exe -m src.run_cegis --protocol consensus --mode cegis_cti --limit 3 --key-env GEMINI_API_KEY_ALT

The default is lock_server, zero_shot, gemini-3.1-flash-lite. Override with
GEMINI_MODEL or --model. HTTP 402 requires checking the selected project's
billing or switching to another authorized Gemini key. No automatic failover.

Each CLI run starts independently. For paired comparisons pass the initial
Attempt.reply to run(..., first=reply) on the same protocol. The limit
includes that first attempt. Both retry modes retain prior answers and use
the same generic formatting feedback on invalid JSON or DSL. Only cegis_cti
includes counterexamples in the next prompt. Local output can show CTIs in
any mode. Verification success, timeout and unknown stop generation.
Generation errors interrupt the run. Token totals are SDK metadata per reply.
A different provider needs a generate(prompt) adapter returning src.cegis.Reply.
Offline tests use scripted replies and real Z3, not measured model performance.

## Thinking pilot

Run one paid trial with python -m src.thinking_trial from the activated environment.
Use --swap for optional relation synonyms only. The trial keeps the protocol
semantics and varies minimal versus medium thinking on Gemini 3.6 Flash,
temperature 0.2, 4096 output tokens, at most three attempts. Offline analysis:
python -m src.trial_report results/<trial-directory>. Pricing assumes December
2026 standard USD rates of 0.75 per million input and 3.75 per million output.

runs.csv counts first-answer tokens in each method's logical trajectory.
Request IDs point into requests.json. Bill each unique request once.
Blank thinking fields mean unavailable. Wall time measures actual elapsed
method execution, excluding shared generation on replay. Z3 milliseconds
sum solver.check calls only. Each method rechecks its shared answer.
Requests include prompts, raw replies, parser diagnostics and CTIs. The
offline report compares recorded SDK prompts to expected retry text.
