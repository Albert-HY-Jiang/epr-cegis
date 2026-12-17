"""Provider-independent candidate generation and symbolic checking."""
from dataclasses import dataclass
import json
from typing import Protocol
from .dsl import DSLParseError
from .verifier import verify, VerificationResult

MODES = ("zero_shot", "cegis_binary", "cegis_cti")


@dataclass(frozen=True)
class Reply:
    text: str
    tokens: int | None = None


class Generator(Protocol):
    def generate(self, prompt: str) -> Reply: ...


@dataclass
class Attempt:
    reply: Reply
    result: VerificationResult | None
    parse_error: str | None = None

    @property
    def status(self):
        return self.result.status if self.result else "invalid"


def initial_prompt(protocol):
    signatures = ", ".join(f"{name}({','.join(args)})"
                           for name, (args, _, _) in protocol.relations.items())
    return f"""Find additional inductive invariant conjuncts. Safety is included automatically.
The conjunction must hold initially and be preserved by each transition.
Return only a JSON array of up to 12 strings, each at most 1000 characters.
Use [] if no strengthening is needed. Use current-state relations only.
Sorts: {', '.join(protocol.sorts)}. Signatures: {signatures}.
Each formula may start with one universal prefix: forall X:Sort, Y:Sort. ...
Bind all variables exactly once. Predicate arguments must be variables of the
declared sorts. Flags take no arguments. Compare same-sort variables with == or !=.
Use parentheses and operators in decreasing precedence: not, and, or, =>, <=>.
Implication associates right. No exists, nested quantifiers, arithmetic or code.
Unrelated syntax example: ["forall X:Item. Red(X) => Visible(X)"]
{protocol.description_for_llm()}"""


def check_reply(protocol, reply):
    try:
        clauses = json.loads(reply.text)
        if not (isinstance(clauses, list) and len(clauses) <= 12 and
                all(isinstance(c, str) and len(c) <= 1000 for c in clauses)):
            return Attempt(reply, None, "Invalid clause array or size")
    except (ValueError, RecursionError) as exc:
        return Attempt(reply, None, f"JSON: {exc}")
    try:
        return Attempt(reply, verify(protocol, clauses))
    except DSLParseError as exc:
        return Attempt(reply, None, f"DSL: {exc}")


DISTILLED = "cegis_cti_distilled"
ALL_MODES = (*MODES, DISTILLED)


def run(protocol, generator: Generator, mode, limit=3, first=None, observe=None, *, seed=None):
    """Reuse a raw first reply for paired trials on the same protocol."""
    if mode not in ALL_MODES or limit < 1:
        raise ValueError("Invalid mode or attempt limit")
    if seed is not None:
        first = seed.reply
    prompt = initial_prompt(protocol)
    history = []
    for i in range(1 if mode == "zero_shot" else limit):
        reply = first if i == 0 and first is not None else generator.generate(prompt)
        attempt = seed if i == 0 and seed is not None else check_reply(protocol, reply)
        history.append(attempt)
        if observe:
            observe(prompt, attempt, i == 0 and first is not None)
        if attempt.status not in ("failed", "invalid"):
            break
        if attempt.status == "invalid":
            feedback = "Invalid JSON or DSL. Follow the format and signatures."
        else:
            feedback = "Verification failed."
            if mode == "cegis_cti":
                feedback += "\n" + attempt.result.cti.format_readable()
            elif mode == DISTILLED:
                from .distilled import distilled
                feedback += "\n" + distilled(protocol, attempt.result.cti)
        prompt += f"\nPrevious answer: {reply.text}\n{feedback}\nReturn a revised complete array."
    return history
