"""Offline non-English speech, used only on Siri's speech worker."""

import ctypes as ct
import threading
import numpy as np
import sounddevice as sd

_lock = threading.Lock()
_engine = None
_samples = []


@ct.CFUNCTYPE(ct.c_int, ct.POINTER(ct.c_short), ct.c_int, ct.c_void_p)
def _collect(buffer, count, events):
    if count:
        _samples.append(ct.string_at(buffer, count * 2))
    return 0


def synthesize(text, language, rate, volume):
    global _engine
    import espeakng_loader as loader

    with _lock:
        if _engine is None:
            lib = loader.load_library()
            hz = lib.espeak_Initialize(2, 0, loader.get_data_path().encode(), 0)
            if hz <= 0:
                raise RuntimeError("Local voice unavailable")
            lib.espeak_SetSynthCallback(_collect)
            _engine = lib, hz
        lib, hz = _engine
        code = language.split("-")[0].split("_")[0]
        code = {"zh": "cmn", "yue": "yue", "no": "nb"}.get(code, code)
        if lib.espeak_SetVoiceByName(code.encode()):
            return None
        lib.espeak_SetParameter(1, max(90, min(300, 160 + int(rate) * 10)), 0)
        lib.espeak_SetParameter(2, max(0, min(100, int(volume))), 0)
        _samples.clear()
        raw = text.encode("utf8")
        if lib.espeak_Synth(raw, len(raw) + 1, 0, 1, 0, 1, None, None):
            raise RuntimeError("Speech generation failed")
        return hz, b"".join(_samples)


def speak(voice, text, language):
    result = synthesize(text, language, voice.c["rate"], voice.c["volume"])
    if not result:
        voice.emit("MIC", "No offline voice for " + language)
        return
    hz, pcm = result
    if not pcm or voice.interrupt.is_set() or voice.quit.is_set():
        return
    # Match Windows' default playback rate.
    target = int(sd.query_devices(kind="output")["default_samplerate"])
    data = np.frombuffer(pcm, np.int16)
    output = np.interp(
        np.arange(0, len(data), hz / target), np.arange(len(data)), data
    ).astype("int16")
    with sd.RawOutputStream(samplerate=target, channels=1, dtype="int16") as stream:
        block = target // 20
        for i in range(0, len(output), block):
            if voice.interrupt.is_set() or voice.quit.is_set():
                stream.abort()
                break
            stream.write(output[i : i + block].tobytes())
