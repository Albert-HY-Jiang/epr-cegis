# Candidate language and research notes

## Rules for future model instructions

Supply the same rules, protocol sorts and typed relation signatures, initial
condition, transitions including unchanged tuples, and safety to every mode.
Request only additional conjuncts as a JSON array of strings. An empty array
means safety alone. JSON is a proposed transport format. The current verifier
accepts a Python list of strings. Never include the reference strengthening,
demo output or test files in the initial prompt.

Each string follows this grammar. Braces mean repetition and brackets mean
optional syntax. Quoted text is literal.

    formula  = ["forall" binding {"," binding} "."] iff
    binding  = id ":" id
    iff      = implies {"<=>" implies}
    implies  = disj ["=>" implies]
    disj     = conj {"or" conj}
    conj     = unary {"and" unary}
    unary    = "not" unary | "(" formula ")" | atom
    atom     = "true" | "false" | id ("==" | "!=") id | id ["(" [id {"," id}] ")"]

Identifiers match [A-Za-z_][A-Za-z_0-9]* and are case sensitive. Whitespace
separates words. Reserved words are forall, exists, not, and, or, true and false.
Boolean literals are formulas. Parenthesized forall blocks are accepted
inside conjunctions, disjunctions and implication conclusions. They cannot
occur under negation, equivalence or an implication antecedent. Inner
variables are local and cannot shadow outer variables. General EPR also permits a leading
existential block before universals. Declare each variable once with a known
sort. Compare only variables of the same sort. Use declared relations with
their exact argument count and sorts. Zero-argument flags accept F or F().
Use current-state names only. No arithmetic, Python,
comments or undeclared constants. Implication associates to the right.

Example for an unrelated signature with sort Item and unary predicates
Red and Visible, for syntax illustration only.

    ["forall X:Item. Red(X) => Visible(X)"]

## Trusted translation

src/dsl.py tokenizes the whole input, checks bindings and signatures, then
builds Z3 expressions directly. The same string is compiled twice. For each
predicate the protocol supplies the current and next declarations. Negation
maps to Not, implication to Implies, and equivalence to Boolean equality.
Malformed inputs raise DSLParseError before verification. Generated code
is never executed. See [Programming Z3](https://theory.stanford.edu/~nikolaj/programmingz3.html).

tests/test_dsl.py independently constructs both Lock Server properties in
Z3Py for both states. It asks whether the parsed and hand-built versions
can disagree. UNSAT establishes equivalence for these four cases. It does
not establish correctness of the full parser or the protocol specification.

## Proposed evaluation design for later milestones

Freeze the benchmark set, prompt, model version, budgets and scoring before
evaluation. Keep pilots separate. Share the initial candidate within each
matched trial. Score it as zero-shot and branch failures into binary and CTI
retries with equal call limits. Track parse failures separately with identical
handling across modes. Only a verified result counts as success. Report
timeouts and other unknown outcomes separately from logical failures.

Report first-attempt success and cumulative success by attempt per protocol.
For initially refuted candidates report how many each feedback method repairs,
with the number eligible. If none fail, repair rate is undefined. Report costs
including feedback tokens. An additional equal-budget independent resampling
control could separate feedback value from extra attempts. Keep easy cases
even if every trial passes. Use held-out protocols of varied difficulty and
avoid generalizing from repeated samples of just one protocol.
