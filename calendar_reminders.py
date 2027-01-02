"""Background reminders for primary Google Calendar occurrences, independent of voice."""

import hashlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal, Slot

import google_link
from google_schedule import ENDPOINT
from integrations import get
from store import HOME

LEAD = 600
SENT = HOME / "calendar-reminders.json"
PAUSED = HOME / "calendar-reminders.off"
SILENT = HOME / "calendar-speech.off"


def upcoming(now):
    token = google_link.token()
    if not token:
        return {}
    start = datetime.fromtimestamp(now, UTC)
    params = {
        "timeMin": start.isoformat(),
        "timeMax": (start + timedelta(hours=2)).isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "fields": "nextPageToken,items(id,status,summary,start)",
        "maxResults": 250,
    }
    result = {}
    while True:
        page = get(ENDPOINT, params.copy(), {"Authorization": "Bearer " + token})
        for event in page["items"]:
            if event.get("status") == "cancelled":
                continue
            point = event["start"]
            try:
                # All-day dates are floating local midnights. Timed events carry offsets.
                stamp = int(
                    datetime.fromisoformat(
                        point.get("dateTime") or point["date"]
                    ).timestamp()
                )
            except (ValueError, TypeError, KeyError):
                continue
            if stamp <= now:
                continue
            key = hashlib.sha256(f"{event['id']}:{stamp}".encode()).hexdigest()
            title = " ".join((event.get("summary") or "Untitled event").split())
            result[key] = (stamp, title, "date" in point)
        if not page.get("nextPageToken"):
            return result
        params["pageToken"] = page["nextPageToken"]


def load_sent():
    try:
        data = json.loads(SENT.read_text("utf8"))
        return {key: stamp for key, stamp in data.items() if isinstance(stamp, int)}
    except (OSError, ValueError, AttributeError):
        return {}


class CalendarReminders(QObject):
    fetched = Signal(int, object)

    def __init__(self, parent, config, notify, announce=None):
        super().__init__(parent)
        self.config = config
        self.notify = notify
        self.announce = announce
        self.spoken = not SILENT.exists()
        self.enabled = not PAUSED.exists()
        self.sent = load_sent()
        self.pending = {}
        self.generation = 0
        self.busy = False
        self.waiting = False
        self.next_sync = 0
        self.last_tick = 0
        self.warned = False
        self.fetched.connect(self.receive)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    def reset(self):
        self.generation += 1
        self.pending.clear()
        self.next_sync = 0
        self.warned = False

    def toggle(self, enabled):
        if enabled:
            PAUSED.unlink(missing_ok=True)
        else:
            PAUSED.touch()
        self.enabled = enabled
        self.reset()

    def toggle_speech(self, enabled):
        if enabled:
            SILENT.unlink(missing_ok=True)
        else:
            SILENT.touch()
        self.spoken = enabled

    def stop(self):
        self.timer.stop()
        self.enabled = False
        self.reset()

    def active(self):
        return (
            self.enabled
            and not {"api", "google_schedule"}.intersection(self.config["disabled"])
            and google_link.FILE.exists()
        )

    def tick(self):
        now = time.time()
        if not self.active():
            if self.pending or self.next_sync:
                self.reset()
            return
        if now - self.last_tick > 15 or now < self.last_tick:
            # Reconcile moves and cancellations after sleep before showing a catch-up.
            self.generation += 1
            self.next_sync = 0
        self.last_tick = now
        if not self.busy and now >= self.next_sync:
            self.waiting = not self.next_sync
            self.busy = True
            self.next_sync = now + 60
            threading.Thread(
                target=self.poll, args=(self.generation, now), daemon=True
            ).start()
        if self.waiting or not self.next_sync:
            return
        # A scheduled notification must not wait for another network round trip.
        self.deliver(now)

    def poll(self, generation, now):
        try:
            result = upcoming(now)
        except Exception:  # noqa: BLE001 - keep scheduled notifications during transient API failures
            result = None
        try:
            self.fetched.emit(generation, result)
        except RuntimeError:
            pass  # Dashboard closed during fetch

    @Slot(int, object)
    def receive(self, generation, result):
        self.busy = False
        self.waiting = False
        if generation != self.generation or not self.active():
            return
        if result is None:
            if not self.warned:
                self.warned = True
                self.notify(
                    "Calendar sync interrupted",
                    "Check your connection or reconnect Google in Siri → Plugins. New reminders may be delayed.",
                )
            return
        self.warned = False
        self.pending = result
        self.deliver(time.time())

    def deliver(self, now):
        due = sorted(
            (stamp, title, all_day, key)
            for key, (stamp, title, all_day) in self.pending.items()
            if stamp - LEAD <= now < stamp and key not in self.sent
        )
        if not due:
            return
        self.sent = {key: stamp for key, stamp in self.sent.items() if stamp > now}
        lines = []
        for stamp, title, all_day, key in due:
            when = (
                "All day tomorrow"
                if all_day
                else datetime.fromtimestamp(stamp).strftime("%I:%M %p")
            )
            lines.append(f"{when} · {title[:90]}")
        minutes = max(1, int((due[0][0] - now + 59) // 60))
        heading = f"Siri · Starts in {minutes} minute" + ("s" if minutes != 1 else "")
        if len(lines) > 1:
            heading = f"Siri · {len(lines)} upcoming events"
        if self.notify(heading, "\n".join(lines)) is False:
            return  # Retry on the next tick if the banner hasn't been exposed yet.
        self.sent.update({key: stamp for stamp, _, _, key in due})
        if self.announce and self.spoken and self.config.get("speak", True):
            phrases = []
            for stamp, title, all_day, _ in due:
                start = datetime.fromtimestamp(stamp)
                if all_day:
                    phrases.append(
                        f"{title} is an all-day event tomorrow, starting at midnight."
                    )
                else:
                    clock = start.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")
                    tomorrow = start.date() > datetime.fromtimestamp(now).date()
                    when = "tomorrow at" if tomorrow else "at"
                    phrases.append(f"{title} starts {when} {clock}.")
            self.announce("Calendar reminder. " + " ".join(phrases), due[0][0])
        try:
            temp = SENT.with_suffix(".tmp")
            temp.write_text(json.dumps(self.sent), "utf8")
            temp.replace(SENT)
        except OSError:
            pass  # In-memory deduplication still works.
