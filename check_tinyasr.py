"""Local smoke test. Optionally pass a directory of 16k mono signed PCM (ta0.pcm, hi0.pcm...)."""

import sys
import tempfile
from pathlib import Path
import numpy as np

from check_voice import synth
from local_speech import synthesize
from store import settings
from voice import Voice


def check(folder=None):
    c = settings()
    c.update(speech="local", local_asr="tinyasr", tinyasr_language="auto")
    voice = Voice(c, lambda *_: None)
    with tempfile.TemporaryDirectory() as temp:
        audio = synth(Path(temp) / "command.wav", "Open the calculator.")
        assert "calculator" in voice.transcribe(audio).lower()
        assert voice.asr_used == "TinyASR" and voice.asr_language == "en"
        assert voice.transcribe(bytes(32000)) == ""
        if folder:
            for path in sorted(folder.glob("*.pcm")):
                text = voice.transcribe(path.read_bytes())
                print(
                    path.name, voice.asr_used, voice.asr_language, len(text), flush=True
                )
                assert (
                    text
                    and voice.asr_used == "TinyASR"
                    and voice.asr_language == path.name[:2]
                )
        fallback = Voice(dict(c, tinyasr_dir=temp), lambda *_: None)
        result = fallback.transcribe(audio)
        print("Missing pack", fallback.asr_used, ascii(result))
        assert fallback.asr_used == "Whisper" and "calculator" in result.lower()
    for lang, phrase in [("ta", "வணக்கம் நீங்கள் எப்படி இருக்கிறீர்கள்"), ("hi", "नमस्ते आप कैसे हैं")]:
        hz, pcm = synthesize(phrase, lang, 0, 80)
        assert len(pcm) > hz and np.max(np.abs(np.frombuffer(pcm, np.int16))) > 100
        print(lang, "speech", round(len(pcm) / (2 * hz), 2), "seconds")


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
