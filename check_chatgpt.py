"""Opt-in local inspection of a visible ChatGPT draft. Does not submit."""

import time

import composer
import gx


def inspect():

    h = gx.handle()
    image, rect, rows = composer.observe(h)
    print("Verified ChatGPT address in Opera GX", flush=True)
    for _ in range(5):
        if composer.verified(rows, "weather"):
            print("Verified weather as a single draft line.")
            return
        time.sleep(0.09)
        _, _, rows = composer.observe(h)
    raise AssertionError("Could not verify the weather draft.")


if __name__ == "__main__":
    inspect()
