"""Compare first-pass coding answers in a CPU- and memory-limited, host-free JS context.

Requires quickjs-ng. Use --mode 14b or --mode 16b with an installed local GGUF.
The benchmark uses fixed prompts and no user history, saved credentials or cloud APIs.
"""

import argparse
import json
import random
import re
import statistics
import subprocess
import threading
import time
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import psutil
import quickjs

from brain import Brain
from store import settings

TASKS = {
    4: "Given two ascending integer arrays a,b with at least one element total, return their combined median in O(log(m+n)) time.",
    32: "Given a string s of parentheses, return the length of its longest contiguous valid parentheses substring in O(n).",
    41: "Given an unsorted integer array a, return the smallest missing positive integer in O(n) time and O(1) auxiliary space.",
    42: "Return total rainwater trapped between unit-width bars of nonnegative integer heights a in O(n) time.",
    84: "Return the largest rectangle area in a histogram of unit-width bars of nonnegative heights a in O(n) time.",
    115: "Given strings s,t, count distinct subsequences of s equal to t in O(|s||t|) time. Empty t has one match. Answer fits in a signed 32-bit integer.",
    410: "Given an array a of nonnegative integers and integer k, split a into exactly k nonempty contiguous segments minimizing the largest segment sum. Return that minimum using binary search.",
    862: "Given a nonempty signed integer array a and positive integer k, return the shortest length of a nonempty subarray with sum at least k, or -1 if absent, in O(n).",
    1235: "Given arrays startTime,endTime,profit of positive integers, return maximum total profit of nonoverlapping jobs. Ending at another start time is allowed. Use O(n log n) time.",
    1289: "Given a nonempty square matrix grid of signed integers, return the minimum sum choosing one entry from each row with consecutive rows choosing different columns. Use O(n^2) time.",
}


def cases(task):
    r = random.Random(4000 + task)
    for i in range(40):
        n = i % 10 + 1
        a = [r.randrange(10) for _ in range(n)]
        if task == 4:
            a = [r.randrange(-5, 6) for _ in range(n)]
            j = r.randrange(n + 1)
            yield [sorted(a[:j]), sorted(a[j:])], statistics.median(a)
        elif task == 32:
            s = "".join(r.choices("()", k=i % 20))
            best = 0
            for j in range(len(s)):
                balance = 0
                for k in range(j, len(s)):
                    balance += 1 if s[k] == "(" else -1
                    if balance < 0:
                        break
                    if not balance:
                        best = max(best, k + 1 - j)
            yield [s], best
        elif task == 41:
            a = [r.randrange(-2, 7) for _ in range(n)]
            yield [a], next(j for j in range(1, n + 2) if j not in a)
        elif task == 42:
            yield (
                [a],
                sum(min(max(a[: j + 1]), max(a[j:])) - x for j, x in enumerate(a)),
            )
        elif task == 84:
            yield (
                [a],
                max(
                    min(a[j:k]) * (k - j) for j in range(n) for k in range(j + 1, n + 1)
                ),
            )
        elif task == 115:
            s = "".join(r.choices("abc", k=i % 11))
            t = "".join(r.choices("abc", k=i % 5))
            yield (
                [s, t],
                sum(
                    "".join(x for j, x in enumerate(s) if mask >> j & 1) == t
                    for mask in range(1 << len(s))
                ),
            )
        elif task == 410:
            k = r.randint(1, n)

            @lru_cache(None)
            def split(j, left):
                if left == 1:
                    return sum(a[j:])
                return min(
                    max(sum(a[j:h]), split(h, left - 1))
                    for h in range(j + 1, n - left + 2)
                )

            yield [a, k], split(0, k)
        elif task == 862:
            a = [r.randint(-10, 10) for _ in range(n)]
            k = r.randint(1, 22)
            yield (
                [a, k],
                min(
                    (
                        h - j
                        for j in range(n)
                        for h in range(j + 1, n + 1)
                        if sum(a[j:h]) >= k
                    ),
                    default=-1,
                ),
            )
        elif task == 1235:
            starts = [r.randint(1, 8) for _ in a]
            ends = [s + r.randint(1, 5) for s in starts]
            profits = [x + 1 for x in a]
            best = 0
            for mask in range(1 << n):
                jobs = sorted(
                    (starts[j], ends[j], profits[j]) for j in range(n) if mask >> j & 1
                )
                if all(x[1] <= y[0] for x, y in zip(jobs, jobs[1:])):
                    best = max(best, sum(job[2] for job in jobs))
            yield [starts, ends, profits], best
        elif task == 1289:
            g = [[r.randint(-10, 10) for _ in range(n)] for _ in range(n)]
            prev = g[0]
            for row in g[1:]:
                prev = [x + min(prev[:j] + prev[j + 1 :]) for j, x in enumerate(row)]
            yield [g], min(prev)


def score(task, answer):
    fence = chr(96) * 3
    match = re.search(
        fence + r"(?:js|javascript)?\s*\n(.*?)" + fence, answer, re.I | re.S
    )
    code = match[1] if match else answer
    correct = 0
    for args, expected in cases(task):
        vm = quickjs.Context()
        vm.set_time_limit(0.1)
        vm.set_memory_limit(16 * 1024**2)
        vm.set_max_stack_size(512 * 1024)
        try:
            got = vm.eval(code + "\n;solve(..." + json.dumps(args) + ")")
            if type(got) in (float, int) and got == expected:
                correct += 1
        except (quickjs.JSException, OverflowError, ValueError):
            continue
    return correct


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["14b", "16b"], required=True)
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    mode = args.mode
    c = settings()
    c.update(
        provider="local",
        model="",
        local_mode=mode,
        **{"local_" + mode: str(args.weights)},
    )
    assert args.weights.is_file()
    args.output.mkdir(exist_ok=True, parents=True)

    def check():
        if psutil.virtual_memory().available < 900 * 1024**2:
            raise RuntimeError("Low memory")
        if time.monotonic() > host.deadline:
            raise TimeoutError()

    host = SimpleNamespace(
        c=c,
        check=check,
        stop=threading.Event(),
        deadline=time.monotonic() + 300,
        emit=lambda *_: None,
        state=lambda *_: None,
        context=[],
        code_active=False,
    )
    b = Brain(host)
    import brain

    with TemporaryDirectory() as tmp:
        actual = brain.HOME

        class Assets:
            def __truediv__(self, x):
                return Path(tmp) / x if x == "model.log" else actual / x

        brain.HOME = Assets()
        metrics = {"gpu_mib": 0, "rss_mib": 0, "min_free_mib": 999999}
        done = threading.Event()

        def sample():
            while not done.wait(1):
                try:
                    metrics["min_free_mib"] = min(
                        metrics["min_free_mib"],
                        psutil.virtual_memory().available // 2**20,
                    )
                    if b.proc:
                        metrics["rss_mib"] = max(
                            metrics["rss_mib"],
                            psutil.Process(b.proc.pid).memory_info().rss // 2**20,
                        )
                    value = subprocess.check_output(
                        [
                            "nvidia-smi",
                            "--query-gpu=memory.used",
                            "--format=csv,noheader,nounits",
                        ],
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                    metrics["gpu_mib"] = max(
                        metrics["gpu_mib"], int(value.splitlines()[0])
                    )
                except (OSError, ValueError, psutil.Error, subprocess.SubprocessError):
                    pass

        monitor = threading.Thread(target=sample, daemon=True)
        monitor.start()
        try:
            t = time.monotonic()
            b.local()
            assert b.mode == mode
            metrics["startup_s"] = round(time.monotonic() - t, 2)
            print(mode, metrics, flush=True)
            for task, description in TASKS.items():
                outfile = args.output / f"{mode}-{task}.json"
                if outfile.exists():
                    continue
                prompt = f"Solve LeetCode {task} in JavaScript. {description} Write a function named solve with arguments in the given order. Return one fenced JavaScript block only, no examples or explanation."
                host.deadline = time.monotonic() + 900
                b.timings = {}
                t = time.monotonic()
                answer = b.answer(prompt)
                elapsed = round(time.monotonic() - t, 2)
                assert b.mode == mode
                row = dict(
                    task=task,
                    mode=mode,
                    seconds=elapsed,
                    passed=score(task, answer),
                    tokens_per_second=round(
                        b.timings.get("predicted_per_second", 0), 2
                    ),
                    **metrics,
                )
                print(row, flush=True)
                outfile.write_text(
                    json.dumps(dict(row, answer=answer), indent=2), "utf8"
                )
        finally:
            done.set()
            b.close()
            monitor.join(5)
            log = Path(tmp) / "model.log"
            if log.exists():
                lines = log.read_text("utf8", errors="replace").splitlines()
                (args.output / f"{mode}-runtime.txt").write_text(
                    "\n".join(
                        line
                        for line in lines
                        if re.search(
                            "offloaded|buffer size|failed|error|timings", line, re.I
                        )
                        and "key" not in line.lower()
                    ),
                    "utf8",
                )


if __name__ == "__main__":
    main()
