"""C2: frozen responses, one shared CTI per seed, paid attempts 2 through 5."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from .cegis import run, check_reply, initial_prompt, Reply, DISTILLED
from .epoch_trial import EpochClient, DecentralizedLock
from .distilled import distilled

ROOT = Path("results/thinking-epoch-c2")
MODEL = "gemini-3.6-flash"
MODES = ("cegis_binary", "cegis_cti", DISTILLED)


class Client(EpochClient):
    database = ROOT/"budget.sqlite"
    cap = 5000000


def source(i):
    path = ROOT.parent/"thinking-epoch-c1"/MODEL/str(i)/"requests.json"
    row = json.loads(path.read_text())[0]
    assert row["mode"] == "zero_shot" and row["status"] == "failed"
    assert row["model"] == MODEL and row["thinking"] == "medium" and row["max_tokens"] == 16384
    assert initial_prompt(DecentralizedLock()) == row["prompt"]
    return row["response"]


def prepare():
    p = DecentralizedLock()
    seeds = {}
    for i in range(1,6):
        text = source(i)
        seed = check_reply(p, Reply(text))
        assert seed.status == "failed"
        print(i, sha256(text.encode()).hexdigest()[:12], seed.result.transition_name)
        sample = distilled(p, seed.result.cti)
        if i == 1:
            print(sample)
        seeds[i] = seed
    return seeds


def worker(job):
    i, mode, seed = job
    path = ROOT/str(i)/f"{mode}.json"
    p = DecentralizedLock()
    client = Client(MODEL, thinking="medium", max_tokens=16384)
    calls = []

    def record(prompt, attempt, shared):
        if shared:
            return
        r = client.last_response
        usage = r.usage_metadata
        calls.append(dict(iteration=len(calls)+2, model=r.model_version, prompt=prompt,
                          wire_match=client.wire_match, response=attempt.reply.text,
                          status=attempt.status, parse_error=attempt.parse_error,
                          finish=str(r.candidates[0].finish_reason) if r.candidates else "empty",
                          api_seconds=client.api_seconds, prompt_tokens=usage.prompt_token_count,
                          completion_tokens=usage.candidates_token_count,
                          thinking_tokens=usage.thoughts_token_count,total_tokens=usage.total_token_count,
                          result=asdict(attempt.result) if attempt.result else None))
        path.write_text(json.dumps(calls,indent=2))

    try:
        h = run(p, client, mode, limit=5, seed=seed, observe=record)
        return i, mode, len(h), h[-1].status
    except Exception as exc:
        return i, mode, type(exc).__name__, getattr(exc,"code",None)
    finally:
        client.client.close()


if __name__ == "__main__":
    seeds = prepare()
    ROOT.mkdir(parents=True, exist_ok=False)
    with sqlite3.connect(Client.database) as db:
        db.execute("CREATE TABLE spend(cost REAL)")
    for i,seed in seeds.items():
        (ROOT/str(i)).mkdir()
        (ROOT/str(i)/"seed.json").write_text(json.dumps(asdict(seed),indent=2))
    jobs = [(i, MODES[(i+j)%3], seed) for i,seed in seeds.items() for j in range(3)]
    with ProcessPoolExecutor(max_workers=9) as pool:
        for result in pool.map(worker,jobs):
            print(result,flush=True)
