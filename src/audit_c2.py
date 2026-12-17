"""C2 offline replay, exact feedback reconstruction and repair-only costs."""
import json
import sqlite3
from .epoch_c2 import ROOT, MODEL, MODES, source, DecentralizedLock
from .audit_full import save
from .cegis import initial_prompt, Reply, check_reply, DISTILLED
from .distilled import distilled
from .verifier import CTI


def feedback(p, status, result, mode):
    if status == "invalid":
        return "Invalid JSON or DSL. Follow the format and signatures."
    assert status == "failed"
    message = "Verification failed."
    if mode != "cegis_binary":
        d = result["cti"]
        for key in ("pre_state", "post_state"):
            if d[key] is not None:
                d[key] = {k:list(map(tuple,v)) for k,v in d[key].items()}
        cti = CTI(**d)
        message += "\n" + (distilled(p,cti) if mode == DISTILLED else cti.format_readable())
    return message


def main():
    p = DecentralizedLock()
    runs = []
    for i in range(1,6):
        path = ROOT/str(i)
        seed = json.loads((path/"seed.json").read_text())
        assert seed["reply"]["text"] == source(i)
        assert check_reply(p,Reply(source(i))).status == "failed"
        for mode in MODES:
            calls = json.loads((path/f"{mode}.json").read_text())
            prompt, text = initial_prompt(p), source(i)
            result = seed["result"]
            status = result["status"]
            for j,a in enumerate(calls,2):
                msg = feedback(p,status,result,mode)
                prompt += f"\nPrevious answer: {text}\n{msg}\nReturn a revised complete array."
                assert prompt == a["prompt"] and a["wire_match"], (i,mode,j)
                assert a["iteration"] == j and a["model"] == MODEL
                text, status, result = a["response"], a["status"], a["result"]
                replay = check_reply(p,Reply(text))
                assert replay.status == status and replay.parse_error == a["parse_error"]
                if result:
                    for k in ("transition_name","failure_type","violated_conjunct","checks"):
                        assert result[k] == getattr(replay.result,k)
            assert 1 <= len(calls) <= 4 and (len(calls)==4 or status in ("verified","timeout","unknown"))
            tokens = {k:sum(a[k] or 0 for a in calls) for k in
                      ("prompt_tokens","completion_tokens","thinking_tokens","total_tokens")}
            cost = (.75*tokens["prompt_tokens"] + 3.75*(tokens["total_tokens"]-tokens["prompt_tokens"]))/1e6
            runs.append(dict(trial=i,mode=mode,status=status,attempts=1+len(calls),
                             errors=sum(a["status"]=="invalid" for a in calls), usd=cost,
                             api_seconds=sum(a["api_seconds"] for a in calls),
                             z3_ms=sum(a["result"]["z3_ms"] for a in calls if a["result"]),
                             **tokens))
    save(ROOT,"runs.csv",runs)
    with sqlite3.connect(ROOT/"budget.sqlite") as db:
        n, total = db.execute("SELECT count(*),sum(cost) FROM spend").fetchone()
    assert n==sum(r["attempts"]-1 for r in runs)
    assert abs(total/1e6-sum(r["usd"] for r in runs)) < 1e-7
    lines = ["| Mode | Repaired | Mean attempts | Parse errors | USD | USD/repair |",
             "|---|---:|---:|---:|---:|---:|"]
    for mode in MODES:
        group = [r for r in runs if r["mode"]==mode]
        ok = sum(r["status"]=="verified" for r in group)
        cost = sum(r["usd"] for r in group)
        per = f"{cost:.5f}" if ok==1 else (f"{cost/ok:.5f}" if ok else "undefined")
        lines.append(f'| {mode} | {ok}/5 | {sum(r["attempts"] for r in group)/5:.1f} | '
                     f'{sum(r["errors"] for r in group)} | {cost:.5f} | {per} |')
        print(mode,[(r["trial"],r["status"],r["attempts"]) for r in group])
    lines.extend(["",f"{n} paid calls audited, USD {total/1e6:.6f} estimated. Attempts include "
                  "the frozen seed. Costs exclude it. Parse errors include JSON and DSL rejections."])
    print("\n".join(lines))
    (ROOT/"findings.md").write_text("\n".join(lines)+"\n")


if __name__ == "__main__":
    main()
