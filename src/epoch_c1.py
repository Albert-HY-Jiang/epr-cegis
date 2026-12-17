"""Two medium-thinking Flash cohorts on the epoch lock only."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sqlite3
from .epoch_trial import EpochClient, DecentralizedLock
from .thinking_trial import trial

ROOT = Path("results/thinking-epoch-c1")
MODELS = ("gemini-3.6-flash", "gemini-3.8-flash")


class C1Client(EpochClient):
    database = ROOT / "budget.sqlite"
    cap = 7000000


def worker(job):
    model, index = job
    try:
        trial(ROOT/model/str(index), provider=C1Client, factories=[DecentralizedLock],
              limit=5, levels=("medium",), model=model, max_tokens=16384)
        return job, "complete"
    except Exception as exc:
        return job, type(exc).__name__, getattr(exc, "code", None)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=False)
    with sqlite3.connect(C1Client.database) as db:
        db.execute("CREATE TABLE spend(cost REAL)")
    jobs = [(m, i) for i in range(1, 6) for m in MODELS]
    with ProcessPoolExecutor(max_workers=10) as pool:
        for outcome in pool.map(worker, jobs):
            print(outcome, flush=True)
