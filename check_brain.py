from agent import Agent
from store import settings


def check():
    c = settings()
    c.update(provider="local", model="", history=False)
    a = Agent(c)
    try:
        steps = a.brain.plan("Use the status tool to check CPU and memory usage.")
        print("Local model plan", steps)
        assert steps == [["status"]]
        assert "CPU" in a.execute(*steps[0])
        for request, expected in [
            ("Could you list visible windows?", [["windows"]]),
            ("Can you bring up the calculator?", [["open_app", "calculator"]]),
        ]:
            plan = a.brain.plan(request)
            print(plan)
            assert plan == expected

    finally:
        a.close()


if __name__ == "__main__":
    check()
