"""Run the three Lock Server acceptance cases without network access."""
import platform
import z3
from src.protocols.lock_server import LockServer
from src.verifier import verify


def main():
    print(f"Python {platform.python_version()} | Z3 {z3.get_version_string()}")
    protocol = LockServer()
    cases = [
        ("Ground truth", protocol.ground_truth_invariants(), ("verified", 6, None, None)),
        ("Safety alone", [], ("failed", 2, "consecution", "connect")),
        ("False strengthening", ["forall S:Server. not semaphore(S)"],
         ("failed", 2, "initiation", None)),
    ]
    for label, clauses, expected in cases:
        result = verify(protocol, clauses)
        print(f"\n{label} | {result.status} | {result.checks} checks")
        if result.cti is not None:
            print(result.cti.format_readable())
        observed = (result.status, result.checks, result.failure_type, result.transition_name)
        if observed != expected or (result.cti is not None) != (expected[0] == "failed"):
            raise SystemExit(f"Expected {expected}, got {result}")


if __name__ == "__main__":
    main()
