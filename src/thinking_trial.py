"""One paired trial. Reuse generation one across all three methods."""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from .cegis import MODES, run
from .run_cegis import PROTOCOLS
from .gemini import Gemini

MODEL = "gemini-3.6-flash"
FIELDS = ("prompt_tokens", "completion_tokens", "thinking_tokens")


def trial(path, swap=False, provider=Gemini, *, factories=None, limit=3,
          levels=("minimal", "medium"), model=MODEL, max_tokens=4096):
    rows, runs = [], []
    path.mkdir(parents=True, exist_ok=False)
    print("Thinking Protocol          Method        Result   Iter Errors Wall(s) Z3(ms)", flush=True)
    for level in levels:
        client = provider(model, thinking=level, max_tokens=max_tokens)
        try:
            for factory in (factories or PROTOCOLS.values()):
                protocol = factory()
                if swap:
                    from .vocabulary import swapped
                    protocol = swapped(protocol)
                first = None
                for mode in MODES:
                    meta = dict(requested_model=model, max_tokens=max_tokens, thinking=level, protocol=protocol.name, mode=mode,
                                vocabulary="swapped" if swap else "original")
                    attempts = []
                    start = perf_counter()

                    def record(prompt, attempt, shared):
                        if shared:
                            assert prompt == seed["prompt"]
                            if mode == "cegis_cti" and attempt.result and attempt.result.cti:
                                seed["branch_cti"] = attempt.result.cti.format_readable()
                            attempts.append(seed)
                            return
                        response = client.last_response
                        usage = response.usage_metadata
                        result = attempt.result
                        item = dict(**meta, request_id=len(rows)+1, iteration=len(attempts)+1,
                                    model=response.model_version, prompt=prompt, api_seconds=vars(client).get("api_seconds"),
                                    response=attempt.reply.text, status=attempt.status,
                                    wire_match=vars(client).get("wire_match"),
                                    parse_error=attempt.parse_error,
                                    finish=str(response.candidates[0].finish_reason) if response.candidates else "empty",
                                    prompt_tokens=getattr(usage, "prompt_token_count", None),
                                    completion_tokens=getattr(usage, "candidates_token_count", None),
                                    thinking_tokens=getattr(usage, "thoughts_token_count", None),
                                    total_tokens=attempt.reply.tokens,
                                    z3_ms=result.z3_ms if result else 0,
                                    cti=result.cti.format_readable() if result and result.cti else None)
                        rows.append(item)
                        attempts.append(item)
                        (path/"requests.json").write_text(json.dumps(rows, indent=2))

                    history = run(protocol, client, mode, limit=limit, first=first, observe=record)
                    wall = perf_counter()-start
                    if first is None:
                        first, seed = history[0].reply, attempts[0]
                    totals = {k: sum(a[k] for a in attempts) if all(a[k] is not None for a in attempts)
                              else None for k in FIELDS}
                    row = dict(**meta, **totals, iterations=len(history), status=history[-1].status,
                               parse_errors=sum(bool(a["parse_error"]) for a in attempts),
                               wall_seconds=round(wall, 4),
                               z3_ms=round(sum(a.result.z3_ms for a in history if a.result), 3),
                               request_ids=" ".join(str(a["request_id"]) for a in attempts))
                    runs.append(row)
                    with (path/"runs.csv").open("w", newline="") as f:
                        writer = csv.DictWriter(f, fieldnames=row.keys())
                        writer.writeheader()
                        writer.writerows(runs)
                    print(f"{level:8} {protocol.name:17} {mode:13} {row['status']:8} {len(history):4} "
                          f"{row['parse_errors']:6} {wall:7.2f} {row['z3_ms']:6.1f}", flush=True)
        finally:
            client.client.close()
    return rows, runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--swap", action="store_true")
    args = parser.parse_args()
    path = Path("results") / datetime.now(timezone.utc).strftime("thinking-%Y%m%dT%H%M%SZ")
    print(path, flush=True)
    try:
        trial(path, args.swap)
    except Exception as exc:
        raise SystemExit(f"Stopped: {type(exc).__name__} {getattr(exc, 'code', '')}") from None
