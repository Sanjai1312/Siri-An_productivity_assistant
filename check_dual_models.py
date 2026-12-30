"""Measure local model speed. Quit Siri first. Add --save to keep the faster GPU setting."""

import json
import sys

import store
from agent import Agent

QUESTION = (
    "Write a Python calculator with add, subtract, multiply and divide functions."
)


def measure(mode, auto):
    config = store.settings()
    config.update(
        provider="local", model="", local_mode=mode, history=False, speed_mode=True
    )
    if auto is not None:
        config["auto_gpu_" + mode] = auto
    agent = Agent(config, lambda *_: None, lambda _: False)
    try:
        # The first run warms up the GPU. Report the second.
        for _ in range(2):
            agent.brain.answer(QUESTION)
        if agent.brain.mode != mode:
            print(f"{mode}: did not start, used {agent.brain.mode}. See model.log")
            return 0
        speed = agent.brain.timings.get("predicted_per_second", 0)
        note = {None: "all layers on GPU", True: "automatic GPU fit"}.get(
            auto, "saved GPU layers"
        )
        if mode in agent.brain.untuned:
            note += ", speed options were rejected"
        print(f"{mode}: {speed:.1f} tokens/s ({note})", flush=True)
        return speed
    finally:
        agent.close()


if __name__ == "__main__":
    measure("3b", None)
    best = {}
    for mode in ("7b", "12b"):
        automatic, fixed = measure(mode, True), measure(mode, False)
        if automatic or fixed:
            best["auto_gpu_" + mode] = automatic >= fixed
    print("Fastest settings:", json.dumps(best))
    if "--save" in sys.argv:
        config = store.settings()
        config.update(best)
        store.save(config)
        print("Saved. Start Siri again.")
