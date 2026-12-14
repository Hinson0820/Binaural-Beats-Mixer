from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from .shapes import PulseShape

LayerRenderer = Callable[
    [
        np.ndarray,
        np.ndarray,
        float | np.ndarray,
        float | np.ndarray,
        PulseShape,
    ],
    tuple[np.ndarray, np.ndarray],
]


@dataclass(frozen=True)
class ModeSpec:
    renderer: LayerRenderer
    beat_scale: float


def render_binaural(
    phi_carrier: np.ndarray,
    phi_beat: np.ndarray,
    amplitude: float | np.ndarray,
    iso_depth: float | np.ndarray,
    shape: PulseShape,
) -> tuple[np.ndarray, np.ndarray]:
    # Pure tones: the pulse shape does not apply to binaural beats
    return amplitude * np.sin(phi_carrier - phi_beat), amplitude * np.sin(
        phi_carrier + phi_beat
    )


def render_iso(
    phi_carrier: np.ndarray,
    phi_pulse: np.ndarray,
    amplitude: float | np.ndarray,
    iso_depth: float | np.ndarray,
    shape: PulseShape,
) -> tuple[np.ndarray, np.ndarray]:
    pulse = (1.0 - iso_depth) + iso_depth * shape(phi_pulse)
    mono = amplitude * pulse * np.sin(phi_carrier)
    return mono, mono.copy()


MODES: dict[str, ModeSpec] = {
    "binaural": ModeSpec(renderer=render_binaural, beat_scale=0.5),
    "iso": ModeSpec(renderer=render_iso, beat_scale=1.0),
}
