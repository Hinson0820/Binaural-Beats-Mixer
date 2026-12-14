from __future__ import annotations

from collections.abc import Callable

import numpy as np

# A pulse shape maps phase over one period (radians, unbounded) to a
# dimensionless envelope in [0, 1], peaking at 1. It shapes the isochronic
# pulse and the CFC envelope; binaural rendering is pure tones and ignores it.
PulseShape = Callable[[np.ndarray], np.ndarray]


def _sine(phase: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.sin(phase))


def _sharp(phase: np.ndarray) -> np.ndarray:
    # Sine cubed: narrower pulses with stronger harmonics at 2x and 3x beat
    return _sine(phase) ** 3


def _drum(phase: np.ndarray) -> np.ndarray:
    # A hit at the start of each period, decaying to ~0.0025 by the wrap
    two_pi = 2.0 * np.pi
    return np.exp(-6.0 * np.mod(phase, two_pi) / two_pi)


SHAPES: dict[str, PulseShape] = {
    "sine": _sine,
    "sharp": _sharp,
    "drum": _drum,
}

VALID_SHAPES = tuple(SHAPES)
