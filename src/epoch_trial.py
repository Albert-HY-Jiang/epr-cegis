"""Experiment B extension. Five paired trials, only the epoch lock."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import os
import json
from unittest.mock import patch
import httpx2
import sqlite3
from .full_trial import Metered
from .protocols.decentralized_lock import DecentralizedLock
from .thinking_trial import trial

ROOT = Path("results") / ("thinking-epoch-%02d" % int(os.getenv("EPOCH_ROUND", "1")))


class EpochClient(Metered):
    database = ROOT / "budget.sqlite"
    cap = 1500000  # microdollars

    def generate(self, prompt):
        # Inspect only outgoing prompt text, never headers or URLs.
        send = httpx2.Client.send
        matches = []

        def inspect(client, request, *args, **kwargs):
            if request.method == "POST":
                body = json.loads(request.content)
                matches.append(body["contents"][0]["parts"][0]["text"] == prompt)
            return send(client, request, *args, **kwargs)

        with patch.object(httpx2.Client, "send", inspect):
            reply = super().generate(prompt)
        self.wire_match = matches == [True]
        return reply


def worker(i):
    try:
        trial(ROOT / str(i), provider=EpochClient, factories=[DecentralizedLock], limit=5)
        return i, "complete"
    except Exception as exc:
        return i, type(exc).__name__, getattr(exc, "code", None)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=False)
    with sqlite3.connect(EpochClient.database) as db:
        db.execute("CREATE TABLE spend(cost REAL)")
    with ProcessPoolExecutor(max_workers=5) as pool:
        for result in pool.map(worker, range(1, 6)):
            print(result, flush=True)
