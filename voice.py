from pathlib import Path
import io
import json
import os
import queue
import re
import threading
import time
import wave

import numpy as np
import sounddevice as sd

from speaker import PROFILE, Playback, Speaker
from store import HOME


def devices():
    return [
        (i, d["name"])
        for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"]
    ]


class Voice:
    def __init__(self, c, emit):
        self.c, self.emit = c, emit
        self.epoch = 0
        self.wake = threading.Event()
        self.push = threading.Event()
        self.quit = threading.Event()
        self.muted = threading.Event()
        self.interrupt = threading.Event()
        self.until = 0
        self.audio = queue.Queue()
        self.reminder_epoch = 0
        self.announcing = False
        self.reply_language = ""
        self.model = self.rec = None
        self.owner = None
        self.tiny = None
        self.asr_language = ""
        self.asr_used = ""
        self.asr_retry = 0

    def start(self):
        for fn in (self.listen, self.speech):
            threading.Thread(target=fn, daemon=True).start()

    def say(self, text):
        self.interrupt.set()
        if self.c["speak"]:
            self.audio.put((text, self.reply_language))

    def announce(self, text, deadline):
        # Queue behind the current answer. Use local SAPI and plain text for event names.
        if self.c["speak"] and not self.quit.is_set():
            self.audio.put((text, "en", deadline, self.reminder_epoch))

    def cancel_announcements(self):
        self.reminder_epoch += 1
        if self.announcing:
            self.interrupt.set()

    def phrases(self, item):
        if isinstance(item, str):
            yield item
            return
        while not self.quit.is_set() and not self.interrupt.is_set():
            try:
                part = item.get(timeout=0.05)
            except queue.Empty:
                continue
            if part is None:
                return
            yield part

    def speech(self):
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        while not self.quit.is_set():
            item = self.audio.get()
            if item is None:
                return
            reminder = len(item) == 4
            if reminder:
                text, language, deadline, epoch = item
                if time.time() >= deadline or not self.c["speak"] or epoch != self.reminder_epoch:
                    continue
                self.announcing = True
            else:
                text, language = item
            self.muted.set()
            if not reminder:
                self.emit("TTS", "start")
            self.interrupt.clear()
            try:
                v = win32com.client.Dispatch("SAPI.SpVoice")
                v.Rate = self.c["rate"]
                v.Volume = self.c["volume"]
                for phrase in self.phrases(text):
                    if not self.c["speak"] or self.interrupt.is_set():
                        break
                    if language and language != "en":
                        from local_speech import speak

                        speak(self, phrase, language)
                        continue
                    v.Speak(phrase, 1 | 16)
                    while not v.WaitUntilDone(50):
                        if self.interrupt.is_set() or self.quit.is_set():
                            v.Speak("", 3)
                            break
                time.sleep(0.28)
            except Exception as e:
                self.emit("MIC", "Speech error " + str(e))
            finally:
                self.announcing = False
                self.muted.clear()
                if not reminder:
                    self.emit("TTS", "end")

    def recognizer(self):
        import vosk

        vosk.SetLogLevel(-1)
        if not hasattr(self, "vosk"):
            self.vosk = vosk.Model(str(HOME / "vosk-model-small-en-us-0.15"))
        self.rec = vosk.KaldiRecognizer(
            self.vosk, 16000, json.dumps([self.c["phrase"].lower(), "[unk]"])
        )

    def detected(self, data):
        if self.rec.AcceptWaveform(data):
            text = json.loads(self.rec.Result())["text"]
        else:
            text = json.loads(self.rec.PartialResult())["partial"]
        return self.c["phrase"].lower() in text

    def verify_wake(self, stream, playback, recent, echoes):
        # A partial hypothesis can precede the end of the last syllable.
        for _ in range(2):
            frame, echo = playback.clean(bytes(stream.read(1600)[0]))
            recent.append(frame)
            echoes.append(echo)
        self.rec.Reset()
        if self.playback_wake(playback):
            return False
        return self.match_wake_frames(recent, echoes)

    def match_wake_frames(self, recent, echoes):
        # Earlier video frames can dominate an unweighted echo count.
        # Consider only echo that overlaps loud microphone speech.
        energy = np.array([np.frombuffer(x, np.int16).std() ** 2 for x in recent[-11:]])
        if (
            energy.sum() <= 0
            or energy[np.array(echoes[-len(energy) :], dtype=bool)].sum()
            > 0.5 * energy.sum()
        ):
            return False
        if not self.c.get("owner_only", False):
            return True
        return self.owner is not None and self.owner.matches(
            b"".join(recent[-11:]), wake=True
        )

    def playback_wake(self, playback):
        # A recording of the enrolled voice on the laptop can match the owner.
        # Reject a simultaneous wake phrase on the digital output as well.
        ref = playback.reference(180)
        if ref is None:
            return False
        data = ref.astype(np.int16).tobytes() + bytes(12800)
        self.rec.Reset()
        try:
            return any(
                self.detected(data[i : i + 3200]) for i in range(0, len(data), 3200)
            )
        finally:
            self.rec.Reset()

    def transcribe(self, pcm):
        self.asr_language = ""
        self.asr_used = self.c["speech"]
        if self.c["speech"] == "openai":
            import httpx

            f = io.BytesIO()
            with wave.open(f, "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", ""))
                w.writeframes(pcm)
            r = httpx.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                data={"model": "whisper-1"},
                files={"file": ("speech.wav", f.getvalue())},
                timeout=30,
            )
            r.raise_for_status()
            return r.json()["text"]
        samples = np.frombuffer(pcm, np.int16).astype("float32") / 32768
        peak = float(np.max(abs(samples), initial=0))
        if peak < 0.002:
            return ""
        samples *= min(16, 0.84 / peak)
        multilingual = self.c.get("local_asr") == "tinyasr"
        if multilingual and time.monotonic() >= self.asr_retry:
            try:
                from tiny_asr import TinyASR

                if self.tiny is None:
                    self.tiny = TinyASR(
                        Path(self.c.get("tinyasr_dir") or HOME / "tinyasr")
                    )
                lang = self.c.get("tinyasr_language", "auto")
                if lang == "auto":
                    lang = self.tiny.detect(
                        samples, self.c.get("preferred_languages", [])
                    )
                if lang in self.tiny.languages:
                    text = self.tiny.transcribe(samples, lang)
                    if text:
                        self.asr_language = lang
                        self.asr_used = "TinyASR"
                        self.emit("MIC", f"Transcribing \u00b7 TinyASR ({lang})")
                        return text
            except Exception as exc:
                self.tiny = None
                self.asr_retry = time.monotonic() + 30
                self.emit(
                    "MIC",
                    f"Transcribing \u00b7 Whisper fallback ({type(exc).__name__})",
                )
        self.asr_used = "Whisper"
        from faster_whisper import WhisperModel

        name = "tiny" if multilingual else self.c["whisper"]
        if name == "base.en":
            name = (
                str(HOME / "base.en")
                if (HOME / "base.en/tokenizer.json").exists()
                else "tiny"
            )
        if name == "tiny":
            name = str(HOME / "tiny")
        for device in dict.fromkeys([self.c["device"], "cpu"]):
            try:
                if not self.model:
                    self.model = WhisperModel(
                        name,
                        device=device,
                        compute_type="int8" if device == "cpu" else "float16",
                        cpu_threads=4,
                    )
                short = len(samples) < 16000 * 5
                segments, info = self.model.transcribe(
                    samples,
                    language=None if multilingual else self.c["language"] or None,
                    beam_size=3,
                    vad_filter=not short,
                    condition_on_previous_text=False,
                    hotwords="Play, YouTube, Spotify, Opera GX, Opera, WhatsApp, ChatGPT text box, Skip Ad, calculator, status"
                    if not multilingual and self.c["language"] == "en"
                    else None,
                )
                self.asr_language = getattr(info, "language", "")
                return " ".join(s.text.strip() for s in segments)
            except RuntimeError:
                self.model = None
                if device == "cpu":
                    raise

    def live(self):
        return self.wake.is_set() or self.push.is_set() or self.until > time.monotonic()

    def listen(self):
        retries = 0
        retry_epoch = None
        while not self.quit.is_set():
            if not self.live():
                time.sleep(0.12)
                continue
            try:
                if self.wake.is_set() and not self.rec:
                    self.recognizer()
                epoch = self.epoch
                dev = self.c["microphone"]
                locked = self.c.get("owner_only", False) and not self.push.is_set()
                if locked and not PROFILE.exists():
                    self.wake.clear()
                    self.until = 0
                    self.emit("MIC", "Error · Set up my voice first")
                    continue
                if locked and self.owner is None:
                    owner = Speaker()
                    owner.load()
                    self.owner = owner
                with (
                    Playback() as playback,
                    sd.RawInputStream(
                        device=None if dev < 0 else dev,
                        samplerate=16000,
                        channels=1,
                        dtype="int16",
                        blocksize=1600,
                    ) as stream,
                ):
                    retries = 0
                    announced = False
                    ambient = []
                    recent = []
                    echoes = []
                    woke = False
                    if self.rec:
                        self.rec.Reset()
                    while (
                        self.live() and not self.quit.is_set() and epoch == self.epoch
                    ):
                        if self.muted.is_set():
                            stream.read(1600)
                            continue
                        if self.push.is_set() or self.until > time.monotonic():
                            break
                        if not self.rec:
                            self.recognizer()
                        if not announced:
                            self.emit("MIC", "Listening for " + self.c["phrase"])
                            announced = True
                        frame, echo = playback.clean(bytes(stream.read(1600)[0]))
                        recent = (recent + [frame])[-12:]
                        echoes = (echoes + [echo])[-10:]
                        ambient.append(float(np.frombuffer(frame, np.int16).std()))
                        ambient = ambient[-30:]
                        if self.detected(frame):
                            if not self.verify_wake(stream, playback, recent, echoes):
                                recent.clear()
                                echoes.clear()
                                continue
                            woke = True
                            break
                    if epoch != self.epoch or not self.live() or self.quit.is_set():
                        continue
                    manual = self.push.is_set()
                    retrying = not manual and not woke and retry_epoch == epoch
                    retry_epoch = None
                    waiting = (
                        (max(0.1, self.until - time.monotonic()) if self.until else 8.0)
                        if not manual
                        else 0
                    )
                    self.emit(
                        "MIC",
                        (
                            "Recording · Say again"
                            if retrying
                            else "Recording · " + self.c["speech"]
                        ),
                    )
                    gate = (
                        max(35, min(180, 3 * float(np.percentile(ambient, 25))))
                        if len(ambient) > 8
                        else 45
                    )
                    # verify_wake reads two more 100 ms frames after detection.
                    # They often contain the start of a short, continuous command.
                    buf = recent[-2:] if woke else []
                    last = max(
                        (
                            n
                            for n, frame in enumerate(buf, 1)
                            if np.frombuffer(frame, np.int16).std() > gate
                        ),
                        default=0,
                    )
                    for i in range(len(buf), 900):
                        if (
                            self.quit.is_set()
                            or epoch != self.epoch
                            or self.muted.is_set()
                            or (manual and not self.push.is_set())
                        ):
                            break
                        if not manual and not self.wake.is_set() and self.until == 0:
                            break
                        data, echo = playback.clean(bytes(stream.read(1600)[0]))
                        buf.append(data)
                        level = float(
                            np.sqrt(
                                np.mean(
                                    np.frombuffer(data, np.int16).astype(float) ** 2
                                )
                            )
                        )
                        self.emit("LEVEL", str(min(100, int(level / 25))))
                        if not echo and level > gate:
                            last = i + 1
                        if not manual and (
                            (
                                last > (3 if woke else 0)
                                and i - last >= 18
                                and (not recent or i >= 22)
                            )
                            or (last <= (3 if woke else 0) and i >= int(waiting * 10))
                            or i >= 450
                        ):
                            break
                self.push.clear()
                self.until = 0
                heard = False
                if (
                    epoch == self.epoch
                    # Ignore the final syllable of the wake phrase if the user
                    # didn't say a command. PTT and follow-ups have no wake tail.
                    and last > (3 if woke else 0)
                    and not self.muted.is_set()
                    and not self.quit.is_set()
                ):
                    # Discard wake-word spill before a pause so a command must
                    # match the speaker on its own, including after a handoff.
                    continuous = woke
                    if woke and len(buf) > 5:
                        for j in range(1, min(6, last - 2)):
                            if all(
                                np.frombuffer(f, np.int16).std() < gate
                                for f in buf[j : j + 2]
                            ):
                                continuous = False
                                buf = buf[j + 2 :]
                                break
                    pcm = b"".join(buf)
                    if (
                        locked
                        and not manual
                        and (self.owner is None or not self.owner.matches(pcm))
                    ):
                        if not retrying and self.wake.is_set() and epoch == self.epoch:
                            retry_epoch = epoch
                            self.until = time.monotonic() + 8
                            self.emit("MIC", "Recording · Say again")
                        else:
                            self.emit("MIC", "Voice not matched")
                        continue
                    if epoch != self.epoch or self.quit.is_set():
                        continue
                    self.emit("MIC", "Transcribing · " + self.c["speech"])
                    # Give the recognizer context when speech ran straight through
                    # the wake phrase. Speaker verification above sees only
                    # the command, never the preceding wake audio.
                    if continuous and self.c["speech"] == "local":
                        full = self.transcribe(b"".join(recent[:-2]) + pcm)
                        phrase = re.escape(self.c["phrase"]).replace(r"\ ", r"[ ,]+")
                        wake = re.search(
                            r"\b(?:" + phrase + r"|siri|nova)\b[,.!? ]*",
                            full,
                            re.IGNORECASE,
                        )
                        # Never dispatch words from before the wake phrase.
                        t = full[wake.end() :] if wake else self.transcribe(pcm)
                    else:
                        t = self.transcribe(pcm)
                    if (
                        epoch == self.epoch
                        and t.strip()
                        and not re.fullmatch(
                            r"(?:hey siri|siri|hey nova|nova|ain.t over|hey no[vb]a)[.!? ]*",
                            t,
                            re.I,
                        )
                    ):
                        heard = True
                        self.emit("HEARD", json.dumps([epoch, t.strip()]))
                if (
                    not heard
                    and not manual
                    and (last or woke)
                    and not retrying
                    and epoch == self.epoch
                    and self.wake.is_set()
                    and not self.muted.is_set()
                ):
                    retry_epoch = epoch
                    self.until = time.monotonic() + 8
                    self.emit("MIC", "Recording · Say again")
                    continue
                if not heard and epoch == self.epoch and not self.quit.is_set():
                    self.emit(
                        "MIC", "No clear speech" if last else "No speech detected"
                    )
                else:
                    self.emit(
                        "MIC", "Standby" if self.wake.is_set() else "Microphone off"
                    )
            except Exception as e:
                if (
                    isinstance(e, sd.PortAudioError)
                    and self.wake.is_set()
                    and retries < 5
                ):
                    retries += 1
                    self.emit("MIC", "Waiting for microphone")
                    self.quit.wait(min(2**retries, 15))
                    continue
                self.wake.clear()
                self.push.clear()
                self.until = 0
                self.emit("MIC", "Error · " + str(e))
