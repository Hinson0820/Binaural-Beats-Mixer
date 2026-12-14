from __future__ import annotations

import wave
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import soundfile as sf

WAV_SUFFIX = ".wav"
FLAC_SUFFIX = ".flac"


def _to_pcm16_bytes(chunk: np.ndarray) -> bytes:
    clipped = np.clip(chunk, -1.0, 1.0)
    return (clipped * 32767).astype(np.int16).tobytes()


def _check_suffix(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix not in (WAV_SUFFIX, FLAC_SUFFIX):
        raise ValueError(
            f"Unsupported audio format {path.suffix!r}: "
            f"use '{WAV_SUFFIX}' or '{FLAC_SUFFIX}'"
        )
    return suffix


def _write_wav(path: Path, chunks: Iterable[np.ndarray], sample_rate: int) -> Path:
    chunk_iterator = iter(chunks)
    first_chunk = next(chunk_iterator, None)
    if first_chunk is None:
        raise ValueError("Cannot write WAV file: no audio chunks provided")

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(_to_pcm16_bytes(first_chunk))
        for chunk in chunk_iterator:
            wf.writeframes(_to_pcm16_bytes(chunk))

    return path


def _write_flac(path: Path, chunks: Iterable[np.ndarray], sample_rate: int) -> Path:
    chunk_iterator = iter(chunks)
    first_chunk = next(chunk_iterator, None)
    if first_chunk is None:
        raise ValueError("Cannot write FLAC file: no audio chunks provided")

    # libsndfile quantizes float input to PCM_16; clip explicitly like the WAV path
    with sf.SoundFile(
        path, mode="w", samplerate=sample_rate, channels=2, subtype="PCM_16"
    ) as flac_file:
        flac_file.write(np.clip(first_chunk, -1.0, 1.0))
        for chunk in chunk_iterator:
            flac_file.write(np.clip(chunk, -1.0, 1.0))

    return path


def write_audio(
    path: str | Path,
    chunks: Iterable[np.ndarray],
    sample_rate: int,
) -> Path:
    out_path = Path(path)
    suffix = _check_suffix(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if suffix == FLAC_SUFFIX:
        return _write_flac(out_path, chunks, sample_rate)
    return _write_wav(out_path, chunks, sample_rate)


def _read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sample_rate = wf.getframerate()
        channels = wf.getnchannels()
        raw = np.frombuffer(wf.readframes(-1), dtype=np.int16).reshape(-1, channels)

    return raw.astype(np.float64) / 32767.0, sample_rate


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    in_path = Path(path)
    if _check_suffix(in_path) == FLAC_SUFFIX:
        data, sample_rate = sf.read(in_path, dtype="float64", always_2d=True)
        return data, int(sample_rate)
    return _read_wav(in_path)
