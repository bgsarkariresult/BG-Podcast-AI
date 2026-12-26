"""Kokoro TTS (offline, no API key) — BK GrowUp ki main awaaz."""
import hashlib
import os
import re
import wave
from pathlib import Path

import numpy as np
import requests

VOICE = os.environ.get("KOKORO_VOICE", "").strip() or "hm_omega"
MODEL_DIR = Path(os.environ.get("KOKORO_DIR", "").strip() or "models")
BASE_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {  # file name -> sha256
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
MAX_PIECE_CHARS = 200
SENTENCE_PAUSE = 0.3  # seconds at speed 1.0
_model = None


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_model():
    """Model ek hi baar load hota hai; files pehli baar download hoti hain."""
    global _model
    if _model is None:
        from kokoro_onnx import Kokoro
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        for name, expected in FILES.items():
            dest = MODEL_DIR / name
            if dest.exists() and _sha256(dest) == expected:
                continue
            print(f"⬇️ Kokoro model download: {name}")
            tmp = dest.with_name(name + ".part")
            with requests.get(BASE_URL + name, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for block in r.iter_content(1 << 20):
                        f.write(block)
            if _sha256(tmp) != expected:
                raise RuntimeError(f"{name}: download kharab hai (checksum mismatch)")
            tmp.replace(dest)
        _model = Kokoro(str(MODEL_DIR / "kokoro-v1.0.onnx"), str(MODEL_DIR / "voices-v1.0.bin"))
    return _model


def split_pieces(text, limit=MAX_PIECE_CHARS):
    """Sentence me todo; bahut lamba sentence shabdon par todo."""
    text = re.sub(r"[\"“”‘’*_#~`<>\[\]{}|\\^@]", " ", text)
    text = re.sub(r"[^\w\s.,!?;:()%&+\-/₹ऀ-ॿ]", " ", text)  # emoji hatao
    pieces = []
    for sentence in re.split(r"(?<=[।.?!])\s+|\n+", text):
        current = ""
        for word in sentence.split():
            if current and len(current) + len(word) + 1 > limit:
                pieces.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if re.search(r"\w", current):
            pieces.append(current)
    return pieces


def synthesize(text, output_wav, speed):
    """Poore text ki 16-bit mono WAV banata hai. Fail hone par exception."""
    model = _load_model()
    audio, rate = [], 0
    for piece in split_pieces(text):
        samples, rate = model.create(piece, voice=VOICE, speed=speed, lang="hi")
        if len(samples) < rate * 0.1:
            raise RuntimeError(f"Kokoro ne audio nahi diya: {piece[:60]}")
        audio += [samples, np.zeros(int(rate * SENTENCE_PAUSE / speed), dtype=samples.dtype)]
    if not audio:
        raise RuntimeError("Script khali hai")
    data = (np.clip(np.concatenate(audio), -1, 1) * 32767).astype("<i2")
    with wave.open(output_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())
