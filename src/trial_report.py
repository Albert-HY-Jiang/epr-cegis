"""Summarize unique requests separately from shared method runs."""
import csv
import json
import sys
from pathlib import Path


def report(path):
    requests = json.loads((path/"requests.json").read_text())
    with (path/"runs.csv").open() as f:
        runs = list(csv.DictReader(f))
    for level in ("minimal", "medium"):
        items = [a for a in requests if a["thinking"] == level]
        if not items:
            continue
        prompt = sum(a["prompt_tokens"] for a in items)
        completion = sum(a["completion_tokens"] or 0 for a in items)
        thought = sum(a["thinking_tokens"] or 0 for a in items)
        total = sum(a["total_tokens"] for a in items)
        cost = (prompt * .75 + (total-prompt) * 3.75)/1e6
        print(level, len(items), prompt, completion, thought, total, round(cost, 6))
        for a in items:
            print(a["request_id"], a["status"], a["parse_error"] or "", a["thinking_tokens"], a["finish"])
    for run in runs:
        history = [requests[int(i)-1] for i in run["request_ids"].split()]
        for a, b in zip(history, history[1:]):
            feedback = "Invalid JSON or DSL. Follow the format and signatures."
            if a["status"] == "failed":
                feedback = "Verification failed."
                if run["mode"] == "cegis_cti":
                    feedback += "\n" + a.get("branch_cti", a["cti"])
            expected = a["prompt"] + "\nPrevious answer: " + a["response"] + "\n" + feedback + "\nReturn a revised complete array."
            if expected != b["prompt"]:
                if not (a["protocol"] == "decentralized_lock" and a["mode"] == "zero_shot"
                        and run["mode"] == "cegis_cti" and a["status"] == "failed"):
                    raise ValueError("Prompt mismatch", b["request_id"])
                from .validate_epoch import validate_accept
                prefix = a["prompt"] + "\nPrevious answer: " + a["response"] + "\nVerification failed.\n"
                suffix = "\nReturn a revised complete array."
                assert b["prompt"].startswith(prefix) and b["prompt"].endswith(suffix)
                witness = b["prompt"][len(prefix):-len(suffix)]
                assert witness.splitlines()[:3] == a["cti"].splitlines()[:3]
                validate_accept(a["response"], witness)
                print("Alternate CTI validated", path, b["request_id"])
    print(len(runs), "runs, retry prompts consistent")


if __name__ == "__main__":
    report(Path(sys.argv[1]))
