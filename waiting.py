"""Run blocking network calls so Stop, Pause and the task deadline still work."""

import queue
import threading


def wait(agent, call):
    """Return call() from a helper thread, checking for cancellation meanwhile."""
    box = queue.Queue()

    def work():
        try:
            box.put((call(), None))
        except Exception as exc:  # noqa: BLE001 - re-raised in the calling thread
            box.put((None, exc))

    threading.Thread(target=work, daemon=True).start()
    while True:
        try:
            value, error = box.get(timeout=0.1)
        except queue.Empty:
            agent.check()
            continue
        if error is not None:
            raise error
        return value


def lines(agent, connect):
    """Yield response lines. Leaving early disconnects so the model stops working."""
    box = queue.Queue()
    left = threading.Event()
    done = object()

    def work():
        try:
            with connect() as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if left.is_set():
                        return
                    box.put((line, None))
            box.put((done, None))
        except Exception as exc:  # noqa: BLE001 - re-raised in the calling thread
            box.put((None, exc))

    threading.Thread(target=work, daemon=True).start()
    try:
        while True:
            try:
                line, error = box.get(timeout=0.1)
            except queue.Empty:
                agent.check()
                continue
            if error is not None:
                raise error
            if line is done:
                return
            yield line
    finally:
        left.set()
