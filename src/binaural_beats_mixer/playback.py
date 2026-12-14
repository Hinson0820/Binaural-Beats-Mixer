from __future__ import annotations

from collections.abc import Iterable

import numpy as np


def play_chunks(chunks: Iterable[np.ndarray], sample_rate: int) -> None:
    # Imported lazily so the core package works without the 'play' extra
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError(
            "sounddevice is required for --play: install it with 'uv sync --extra play'"
        ) from exc

    audio = np.concatenate(
        [np.asarray(chunk, dtype=np.float32) for chunk in chunks], axis=0
    )
    if len(audio) == 0:
        raise ValueError("Cannot play audio: no chunks provided")

    sd.play(audio, sample_rate)
    sd.wait()
