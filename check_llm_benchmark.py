"""Compare local models on identical text questions. No desktop actions or cloud calls."""

import json
import sys
import time

import psutil

from agent import Agent
from store import HOME, settings


def run(folder, layers):
    c = settings()
    c.update(
        provider="local", model="", local_7b=folder, gpu_layers=layers, history=False,
        local_mode="7b", auto_gpu_7b=False
    )
    a = Agent(c, lambda *_: None, lambda _: False)
    rows = []
    try:
        for question in [
            "What is machine learning?",
            "How does it work?",
            "Give me an example.",
            "What is the capital of France?",
            "Why does the sky look blue?",
        ]:
            start = time.monotonic()
            answer = a.brain.answer(question)
            seconds = time.monotonic() - start
            assert not a.brain.use_backup and answer.strip()
            a.context.append((question, answer))
            timing = a.brain.timings
            row = dict(
                seconds=round(seconds, 2),
                tps=round(timing.get("predicted_per_second", 0), 2),
                tokens=timing.get("predicted_n"),
                ram=round(
                    psutil.Process(a.brain.proc.pid).memory_info().rss / 2**30, 2
                ),
                free=round(psutil.virtual_memory().available / 2**30, 2),
                answer=answer,
            )
            rows.append(row)
            print(json.dumps(row), flush=True)
        assert "paris" in rows[3]["answer"].lower()
        (HOME / f"bench-{'7b' if folder else '3b'}-{layers}.json").write_text(
            json.dumps(rows, indent=2), "utf8"
        )
    finally:
        a.close()


if __name__ == "__main__":
    run(sys.argv[2] if len(sys.argv) > 2 else "", int(sys.argv[1]))
