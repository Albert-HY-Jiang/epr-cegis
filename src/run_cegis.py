"""Run a single protocol from the project root."""
import argparse
import os
from .cegis import ALL_MODES, run
from .gemini import Gemini
from .protocols.lock_server import LockServer
from .protocols.two_phase_commit import TwoPhaseCommit
from .protocols.consensus import Consensus

PROTOCOLS = {p.name: p for p in (LockServer, TwoPhaseCommit, Consensus)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol", choices=PROTOCOLS, default=LockServer.name)
    parser.add_argument("--mode", choices=ALL_MODES, default="zero_shot")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--model", default=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"))
    parser.add_argument("--key-env", default="GEMINI_API_KEY")
    args = parser.parse_args()
    if args.limit < 1 or not os.getenv(args.key_env):
        parser.error("Provide a positive limit and a populated API key environment variable.")
    print(args.protocol, args.mode, args.model)
    provider = Gemini(args.model, args.key_env)
    try:
        history = run(PROTOCOLS[args.protocol](), provider, args.mode, args.limit)
    except Exception as exc:
        # Avoid exposing credentials or request bodies via SDK exception strings.
        if getattr(exc, "code", None) == 402:
            raise SystemExit("Gemini HTTP 402: check project billing or use --key-env with another key variable.") from None
        raise SystemExit(f"Run interrupted: {type(exc).__name__}, code {getattr(exc, 'code', None)}") from None
    finally:
        provider.client.close()
    for i, attempt in enumerate(history, 1):
        print(i, attempt.status, "tokens", attempt.reply.tokens, ascii(attempt.reply.text))
        if attempt.result and attempt.result.cti:
            print(attempt.result.cti.format_readable())
    return 0 if history[-1].status == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
