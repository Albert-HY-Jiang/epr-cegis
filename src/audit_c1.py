"""Offline C1 audit and matched-method summary."""
import csv
import json
import sqlite3
from collections import Counter
from .audit_full import save
from .cegis import MODES, Reply, check_reply, initial_prompt
from .epoch_c1 import ROOT, MODELS, DecentralizedLock
from .trial_report import report


def main():
    calls, runs = [], []
    p = DecentralizedLock()
    lines = ["# C1 | Decentralized lock, medium thinking, 16,384 tokens",
             "Five shared starts per model. At most five attempts per method.",
             "", "| Model | Mode | Verified | Mean attempts | Mean API s | Mean Z3 ms | USD | USD per success |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for model in MODELS:
        for i in range(1, 6):
            path = ROOT/model/str(i)
            report(path)
            items = json.loads((path/"requests.json").read_text())
            for j, a in enumerate(items, 1):
                assert a["wire_match"] and a["request_id"] == j
                assert a["thinking"] == "medium" and a["requested_model"] == model
                assert a["max_tokens"] == 16384 and a["protocol"] == p.name
                assert a["prompt"].startswith(initial_prompt(p))
                assert check_reply(p, Reply(a["response"])).status == a["status"]
                a["usd"] = (.75*a["prompt_tokens"] + 3.75*(a["total_tokens"]-a["prompt_tokens"]))/1e6
                calls.append(dict(trial=i, **a))
            with (path/"runs.csv").open() as f:
                rows = list(csv.DictReader(f))
            assert [r["mode"] for r in rows] == list(MODES)
            for r in rows:
                h = [items[int(k)-1] for k in r["request_ids"].split()]
                assert h[0] is items[0] and h[-1]["status"] == r["status"]
                assert all(a["mode"] == r["mode"] for a in h[1:])
                runs.append(dict(trial=i, **r, initial=h[0]["status"],
                                 logical_feedback=sum(a["status"]=="failed" for a in h[:-1]),
                                 trajectory_api_s=sum(a["api_seconds"] for a in h),
                                 trajectory_usd=sum(a["usd"] for a in h)))
        aa = [a for a in calls if a["requested_model"] == model]
        print("STATS", model, len(aa), Counter(a["model"] for a in aa),
              Counter((a["finish"],a["status"]) for a in aa),
              [sum(a[k] or 0 for a in aa) for k in ("prompt_tokens","completion_tokens","thinking_tokens","total_tokens","usd")])
        for mode in MODES:
            group = [r for r in runs if r["requested_model"] == model and r["mode"] == mode]
            success = sum(r["status"] == "verified" for r in group)
            cost = sum(r["trajectory_usd"] for r in group)
            per = f"{cost/success:.5f}" if success else "undefined"
            avg = " | ".join(f"{sum(float(r[k]) for r in group)/5:.2f}"
                             for k in ("iterations","trajectory_api_s","z3_ms"))
            lines.append(f"| {model} | {mode} | {success}/5 | {avg} | {cost:.5f} | {per} |")
            print("STATS",mode,[(r["initial"],r["status"],r["iterations"]) for r in group],
                  sum(r["logical_feedback"] for r in group))
    save(ROOT,"runs.csv",runs)
    save(ROOT,"calls.csv",[{k:v for k,v in a.items() if k not in ("prompt","response","cti","branch_cti")} for a in calls])
    with sqlite3.connect(ROOT/"budget.sqlite") as db:
        n,cost = db.execute("SELECT count(*),sum(cost) FROM spend").fetchone()
    assert n == len(calls) and abs(cost/1e6-sum(a["usd"] for a in calls)) < 1e-7
    lines.extend(["",f"{n} unique requests. Estimated spend USD {cost/1e6:.6f}.",
                  "Method costs include shared seeds. Actual spend counts each once."])
    print("\n".join(lines))
    (ROOT/"findings.md").write_text("\n".join(lines)+"\n")


if __name__ == "__main__":
    main()
