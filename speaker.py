"""Local speaker verification and reference-based laptop audio suppression."""

import time
from collections import deque

import numpy as np
import win32crypt

from store import HOME

PROFILE = HOME / "voice-profile.dpapi"


def unit(x):
    n = np.linalg.norm(x)
    if not np.isfinite(n) or n < 1e-7:
        raise ValueError("No clear voice detected")
    return x / n


class Speaker:
    def __init__(self):
        import sherpa_onnx as sh

        self.net = sh.SpeakerEmbeddingExtractor(
            sh.SpeakerEmbeddingExtractorConfig(
                model=str(HOME / "speaker.onnx"), num_threads=2
            )
        )
        self.profile = None

    def vector(self, pcm):
        x = np.frombuffer(pcm, np.int16).astype(np.float32)
        x = x[: len(x) // 320 * 320]
        if len(x) < 6400:
            return None
        level = x.reshape(-1, 320).std(axis=1)
        active = np.flatnonzero(level > max(45, level.max() * 0.075))
        if len(active) < 13:
            return None
        x = x[max(0, active[0] - 4) * 320 : (active[-1] + 5) * 320]
        s = self.net.create_stream()
        s.accept_waveform(16000, x / 32768)
        s.input_finished()
        if not self.net.is_ready(s):
            return None
        return unit(np.asarray(self.net.compute(s), dtype=np.float32))

    def save(self, vectors, path=PROFILE):
        data = np.stack(vectors).astype("<f4")
        if data.shape != (5, self.net.dim):
            raise ValueError("Incomplete profile")
        encrypted = win32crypt.CryptProtectData(
            data.tobytes(), "NOVA speaker v1", None, None, None, 1
        )
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(encrypted)
        tmp.replace(path)
        self.profile = data

    def load(self, path=PROFILE):
        _, raw = win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)
        self.profile = np.frombuffer(raw, "<f4").reshape(5, self.net.dim)

    def matches(self, pcm, wake=False):
        if self.profile is None:
            self.load()
        v = self.vector(pcm)
        if v is None:
            return False
        center = unit(self.profile.mean(axis=0))
        if wake:
            return (
                v @ unit(self.profile[:3].mean(axis=0)) >= 0.52 and v @ center >= 0.40
            )
        overall = v @ center
        if overall >= 0.45:
            return True
        # Three wake samples can dominate the mean for a short command.
        # Require agreement with both independently enrolled command samples.
        commands = self.profile[3:]
        return bool(
            overall >= 0.32
            and np.min(commands @ v) >= 0.30
            and v @ unit(commands.mean(axis=0)) >= 0.45
        )


class Playback:
    """Keep only a short rolling reference from the default WASAPI output."""

    def __init__(self):
        self.frames = deque(maxlen=200)
        self.stream = self.pa = None

    def __enter__(self):
        import pyaudiowpatch as pa

        self.pa = pa.PyAudio()
        try:
            d = self.pa.get_default_wasapi_loopback()
            rate = int(d["defaultSampleRate"])
            count = d["maxInputChannels"]

            def receive(data, n, info, status):
                self.frames.append((time.monotonic(), data))
                return None, pa.paContinue

            self.rate, self.channels = rate, count
            self.stream = self.pa.open(
                format=pa.paInt16,
                channels=count,
                rate=rate,
                input=True,
                input_device_index=d["index"],
                frames_per_buffer=rate // 100,
                stream_callback=receive,
            )
        except (LookupError, OSError):
            # No usable output device means there is no laptop audio to cancel.
            # Keep the microphone working and pass its audio through unchanged.
            self.__exit__()
        except Exception:
            self.__exit__()
            raise
        return self

    def __exit__(self, *args):
        if self.stream:
            self.stream.close()
        if self.pa:
            self.pa.terminate()
        self.stream = self.pa = None
        self.frames.clear()

    def reference(self, blocks=48):
        frames = list(self.frames)[-blocks:]
        if not frames or time.monotonic() - frames[-1][0] > 0.38:
            return None
        frames = [(t, b) for t, b in frames if frames[-1][0] - t < blocks * 0.01]
        x = (
            np.frombuffer(b"".join(b for _, b in frames), np.int16)
            .reshape(-1, self.channels)
            .mean(axis=1)
        )
        if abs(x).max(initial=0) < 15:
            return None
        if self.rate == 48000:
            return x[: len(x) // 3 * 3].reshape(-1, 3).mean(axis=1)
        return np.interp(np.arange(0, len(x), self.rate / 16000), np.arange(len(x)), x)

    def clean(self, pcm):
        ref = self.reference()
        if ref is None:
            return pcm, False
        return self.filter(pcm, ref)

    def filter(self, pcm, ref):
        # Align the speaker reference to each mic block despite device latency.
        x = np.frombuffer(pcm, np.int16).astype(float)
        n = len(x)
        if len(ref) < n or x.std() < 5:
            return pcm, False
        x -= x.mean()
        size = 1 << (len(ref) + n - 1).bit_length()
        fft, ifft = np.fft.rfft, np.fft.irfft
        corr = ifft(fft(ref, size) * fft(x, size).conj(), size)[: len(ref) - n + 1]
        power = np.r_[0, np.cumsum(ref**2)]
        score = abs(corr) / np.sqrt((power[n:] - power[:-n] + n * 30**2) * (x @ x + 1))
        k = score.argmax()
        if score[k] < 0.14:
            return pcm, False
        r = ref[k : k + n]
        # Estimate the room transfer function in frequency bands. Preserve
        # independent near-field speech when the two voices overlap.
        a, b = fft(x), fft(r)

        def smooth(v):
            return np.convolve(v, np.ones(17) / 17, mode="same")

        predicted = b * smooth(a * b.conj()) / (smooth(abs(b) ** 2) + 1e5)
        residual = a - predicted
        mask = np.maximum(0.08, 1 - 1.5 * abs(predicted) / (abs(residual) + 1))
        y = ifft(residual * mask, n)
        echo = score[k] > 0.56 and y.std() < 0.58 * x.std()
        if echo:
            y *= 0.06
        return np.clip(y, -32768, 32767).astype(np.int16).tobytes(), bool(echo)
