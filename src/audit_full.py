"""Audit and aggregate all five repetitions locally without API calls."""
from collections import Counter
import csv
import json
import sqlite3
import argparse
from .full_trial import ROOT
from .trial_report import report
from .cegis import Reply, check_reply, initial_prompt, MODES
from .run_cegis import PROTOCOLS


def save(root, name, rows):
    with (root/name).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main(root=ROOT, protocols=PROTOCOLS):
    runs, calls = [], []
    for i in range(1,6):
        path = root/str(i)
        report(path)
        items = json.loads((path/"requests.json").read_text())
        with (path/"runs.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == len({(r["protocol"], r["mode"], r["thinking"]) for r in rows}) == 6 * len(protocols)
        for a in items:
            p = protocols[a["protocol"]]()
            assert a["prompt"].startswith(initial_prompt(p))
            assert check_reply(p, Reply(a["response"])).status == a["status"]
            a["trial"] = i
            a["usd"] = (.75*a["prompt_tokens"]+3.75*(a["total_tokens"]-a["prompt_tokens"]))/1e6
            calls.append(a)
        seeds = {}
        for r in rows:
            h = [items[int(k)-1] for k in r["request_ids"].split()]
            key = r["thinking"], r["protocol"]
            assert seeds.setdefault(key,h[0]["request_id"]) == h[0]["request_id"]
            assert h[0]["mode"] == "zero_shot" and h[-1]["status"] == r["status"]
            assert all((a["thinking"],a["protocol"])==key for a in h)
            assert all(a["mode"]==r["mode"] for a in h[1:])
            runs.append(dict(trial=i, **r, initial=h[0]["status"],
                             trajectory_api_s=sum(a["api_seconds"] for a in h),
                             trajectory_usd=sum(a["usd"] for a in h)))
    save(root, "runs.csv",runs)
    save(root, "calls.csv",[{k:v for k,v in a.items() if k not in ("prompt","response","cti","branch_cti")} for a in calls])
    with sqlite3.connect(root/"budget.sqlite") as db:
        count, cost = db.execute("SELECT count(*),sum(cost) FROM spend").fetchone()
    print("ledger",count,cost/1e6,"responses",len(calls),sum(a["usd"] for a in calls))
    print("models",Counter(a["model"] for a in calls))
    print("retry inputs",Counter((a["mode"], "cti" if "Pre-state" in a["prompt"] else "other") for a in calls))
    for level in ("minimal","medium"):
        aa = [a for a in calls if a["thinking"]==level]
        rr = [r for r in runs if r["thinking"]==level]
        print(level,len(aa),[sum(a[k] or 0 for a in aa) for k in ("prompt_tokens","completion_tokens","thinking_tokens","total_tokens","api_seconds","usd")],
              Counter(a["finish"] for a in aa),Counter(a["parse_error"] for a in aa))
        print("missing thoughts",sum(a["thinking_tokens"] is None for a in aa))
        for protocol in protocols:
            print(protocol,[[r["status"][0]+r["iterations"] for r in rr if r["protocol"]==protocol and r["mode"]==m] for m in MODES])
        for m in MODES:
            group = [r for r in rr if r["mode"]==m]
            print(m,Counter((r["initial"],r["status"]) for r in group),
                  [round(sum(float(r[k]) for r in group)/len(group),4) for k in ("iterations","trajectory_api_s","z3_ms")],
                  round(sum(r["trajectory_usd"] for r in group),6))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--epoch", action="store_true")
    if parser.parse_args().epoch:
        from .epoch_trial import ROOT as epoch_root, DecentralizedLock
        main(epoch_root, {DecentralizedLock.name: DecentralizedLock})
    else:
        main()
