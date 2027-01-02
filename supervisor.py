"""One supervisor per Agent. The COM worker owns the model, tools and SQLite connection."""

from collections import deque
from dataclasses import dataclass

from specialists import Assignment, CodingAgent, ResponseAgent, ReviewAgent, specialists


@dataclass(frozen=True)
class Report:
    number: int
    tool: str
    specialist: str
    finding: str


class Supervisor:
    def __init__(self, host):
        self.host = host
        self.reviewer = ReviewAgent()
        self.coder = CodingAgent()
        self.responder = ResponseAgent()
        self.roles = {actor.name: actor for actor in specialists()}
        self.owners = {}
        for actor in self.roles.values():
            for tool in actor.tools:
                if tool in self.owners:
                    raise ValueError("Multiple owners for " + tool)
                self.owners[tool] = actor
        if self.owners.keys() != host.tools.keys():
            raise ValueError(
                "Check specialist assignments for "
                + str(self.owners.keys() ^ host.tools.keys())
            )
        self.reset()

    def reset(self):
        self.reports = []
        self.needs_review = False
        self.incomplete = False
        self.summary_only = False

    def report(self, role, action):
        self.host.emit("TEAM", f"{role} · {action}")

    def plan(self, text):
        self.report("Supervisor", "Break down the request")
        steps = self.roles["Files"].plan(text)
        if steps:
            self.report(
                "Files", "Locate the latest match and pass its text to Synthesis"
            )
            self.summary_only = True
            return steps
        return self.host.route(text)

    def answer(self, text):
        if "answer" in self.host.c["disabled"]:
            raise PermissionError("Disabled tool answer")
        return self.responder.answer(self, text)

    def delegate_plan(self, text):
        self.report("Planner", "Propose a sequence of registered tools")
        return self.host.brain.plan(text)

    def review_close(self, tool, result, pending):
        self.host.check()
        role = "Browser" if tool == "close_tab" else "Desktop"
        finding = self.reviewer.inspect(Assignment(1, tool, ()), result)
        self.report(
            "Reviewer",
            "Waiting for a selection"
            if pending
            else finding.note or "Close result received",
        )
        self.host.store.agent_outcome(role, tool, finding.issue)
        self.needs_review = bool(finding.issue and not pending)

    def execute(self, steps):
        """Only validated steps enter the queue. A finding blocks all dependent work."""
        host = self.host
        host.validate(steps)
        for name, *_ in steps:
            host.check_enabled(name)
        jobs = deque(
            Assignment(i, step[0], tuple(step[1:])) for i, step in enumerate(steps, 1)
        )
        results = []
        while jobs:
            host.check()
            task = jobs.popleft()
            actor = self.owners[task.tool]
            host.state(
                "RUNNING", f"{task.number}/{len(steps)} · {actor.name} · {task.tool}"
            )
            self.report("Supervisor", f"Delegate {task.tool} to {actor.name}")
            host.explicit_input = host.direct_plan and task.tool in (
                "input_control",
                "desktop",
            )
            try:
                value = actor.perform(host, task)
                host.check()
                finding = self.reviewer.inspect(task, value)
                # A fallback search may change the ranking. Never use it to choose a
                # document for a later read/open operation without a new request.
                if finding.issue and not jobs:
                    alternative = actor.recover(host, task, finding)
                    if alternative:
                        host.validate([[alternative.tool, *alternative.args]])
                        host.check()
                        self.report(
                            "Reviewer", "Retry a read-only search without filler words"
                        )
                        value = actor.perform(host, alternative)
                        host.check()
                        finding = self.reviewer.inspect(alternative, value)
            finally:
                host.explicit_input = False
            if task.tool in ("open_app", "window") and (
                host.launcher.pending or host.window_close.pending
            ):
                self.incomplete = True
            self.reports.append(
                Report(task.number, task.tool, actor.name, finding.issue)
            )
            host.store.agent_outcome(actor.name, task.tool, finding.issue)
            self.report("Reviewer", finding.note or f"{task.tool} returned a result")
            host.previous = "" if task.tool in ("google_schedule", "calendar_change", "workspace", "mobile", "whatsapp") else value
            results.append(value)
            if finding.issue or self.incomplete:
                self.incomplete = True
                self.needs_review = not (
                    host.launcher.pending or host.window_close.pending
                )
                if jobs:
                    results.append(
                        f"Stopped before {jobs[0].tool}. Confirm the previous result first."
                    )
                host.previous = ""
                break
            host.emit("PROGRESS", str(int(task.number * 100 / len(steps))))
        if self.summary_only:
            # Do not expose the intermediate document body, including on review failure.
            if self.incomplete and jobs:
                return "\n".join(results[-2:])
            return results[-1]
        return "\n\n".join(results)
