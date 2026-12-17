"""Postprocess audited epoch runs. No network access."""
import csv
import json
from collections import Counter
from .epoch_trial import ROOT
from .cegis import MODES


def summarize():
    with (ROOT/"runs.csv").open() as f:
        runs = list(csv.DictReader(f))
    data = {str(i): json.loads((ROOT/str(i)/"requests.json").read_text()) for i in range(1,6)}
    calls = [a for group in data.values() for a in group]
    text = ["# Decentralized lock with epochs | Experiment B",
            "Five paired repetitions per level. One shared first answer, then up to four retries per branch.",
            "", "| Thinking | Method | Verified | Mean attempts | Mean API s | Mean solver ms | USD | USD/success |",
            "|---|---|---:|---:|---:|---:|---:|---:|"]
    for level in ("minimal", "medium"):
        for mode in MODES:
            group = [r for r in runs if r["thinking"]==level and r["mode"]==mode]
            assert len(group)==5
            successes = sum(r["status"]=="verified" for r in group)
            cost = sum(float(r["trajectory_usd"]) for r in group)
            per = f"{cost/successes:.5f}" if successes else "undefined"
            averages = " | ".join(f"{sum(float(r[k]) for r in group)/5:.2f}"
                                  for k in ("iterations","trajectory_api_s","z3_ms"))
            text.append(f"| {level} | {mode} | {successes}/5 | {averages} | {cost:.5f} | {per} |")
            feedback = Counter()
            for r in group:
                h = [data[r["trial"]][int(k)-1] for k in r["request_ids"].split()]
                feedback.update(a["status"] for a in h[:-1])
            print(level, mode, "feedback after", feedback, "final",Counter(r["status"] for r in group))
        aa = [a for a in calls if a["thinking"]==level]
        print(level,Counter(a["status"] for a in aa),Counter(a["finish"] for a in aa))
        print(Counter(a["cti"].splitlines()[2].split("(")[0] for a in aa if a["cti"] and "Transition:" in a["cti"]))
        print(Counter((a["parse_error"] or "OK").split(":")[0] for a in aa))
    total=sum(.75*a["prompt_tokens"]+3.75*(a["total_tokens"]-a["prompt_tokens"]) for a in calls)/1e6
    text += ["",f"Unique requests: {len(calls)}. Estimated spend: \u0024{total:.6f}.",
             "Method costs include the shared first answer. Unique spend counts it once.",
             "Rates in USD per million tokens: 0.75 input and 3.75 output including thinking."]
    print("\n".join(text))
    (ROOT/"findings.md").write_text("\n".join(text)+"\n")


if __name__ == "__main__":
    summarize()
