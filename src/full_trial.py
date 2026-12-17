"""Five paired repetitions, isolated solver processes and shared spend guard."""
import sqlite3
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
from .thinking_trial import trial, Gemini

ROOT = Path("results/thinking-full-01")
DB = ROOT / "budget.sqlite"


class Metered(Gemini):
    database = DB
    cap = 600000

    def generate(self, prompt):
        # Reserve input at one token per UTF-8 byte plus overhead, and full output.
        reserve = (len(prompt.encode()) + 512) * .75 + self.max_tokens * 3.75
        with sqlite3.connect(self.database, timeout=30) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT coalesce(sum(cost),0) FROM spend").fetchone()[0] + reserve > self.cap:
                raise RuntimeError("budget")
            idx = db.execute("INSERT INTO spend(cost) VALUES (?)", (reserve,)).lastrowid
        start = perf_counter()
        reply = super().generate(prompt)
        self.api_seconds = perf_counter() - start
        u = self.last_response.usage_metadata
        cost = .75*u.prompt_token_count + 3.75*(u.total_token_count-u.prompt_token_count)
        with sqlite3.connect(self.database, timeout=30) as db:
            db.execute("UPDATE spend SET cost=? WHERE rowid=?", (cost, idx))
        return reply


def worker(i):
    try:
        trial(ROOT / str(i), provider=Metered)
        return i, "complete"
    except Exception as exc:
        return i, type(exc).__name__, getattr(exc, "code", None)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=False)
    with sqlite3.connect(DB) as db:
        db.execute("CREATE TABLE spend(cost REAL)")
    with ProcessPoolExecutor(max_workers=3) as pool:
        for result in pool.map(worker, range(1, 6)):
            print(result, flush=True)
