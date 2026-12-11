from __future__ import annotations

import wave
from collections.abc import Iterable
from pathlib import Path

import numpy as np


def _to_pcm16_bytes(chunk: np.ndarray) -> bytes:
    clipped = np.clip(chunk, -1.0, 1.0)
    return (clipped * 32767).astype(np.int16).tobytes()


def write_wav(
    path: str | Path,
    chunks: Iterable[np.ndarray],
    sample_rate: int,
) -> Path:
    chunk_iterator = iter(chunks)
    first_chunk = next(chunk_iterator, None)
    if first_chunk is None:
        raise ValueError("Cannot write WAV file: no audio chunks provided")

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(_to_pcm16_bytes(first_chunk))
        for chunk in chunk_iterator:
            wf.writeframes(_to_pcm16_bytes(chunk))

    return out_path


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sample_rate = wf.getframerate()
        channels = wf.getnchannels()
        raw = np.frombuffer(wf.readframes(-1), dtype=np.int16).reshape(-1, channels)

    return raw.astype(np.float64) / 32767.0, sample_rate
