from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

LayerRenderer = Callable[
    [np.ndarray, np.ndarray, float | np.ndarray, float],
    tuple[np.ndarray, np.ndarray],
]


@dataclass(frozen=True)
class ModeSpec:
    renderer: LayerRenderer
    beat_scale: float


def accumulate_phase(
    phi_start: float,
    freq: float | np.ndarray,
    sample_rate: int,
    n: int,
) -> tuple[np.ndarray, float]:
    if n == 0:
        return np.empty(0, dtype=np.float64), phi_start

    step = 2.0 * np.pi / sample_rate
    if isinstance(freq, np.ndarray):
        dphi = step * freq
        phi = phi_start + np.concatenate(([0.0], np.cumsum(dphi[:-1])))
        phi_end = float((phi[-1] + dphi[-1]) % (2.0 * np.pi))
        return phi, phi_end

    dphi = step * freq
    phi = phi_start + dphi * np.arange(n)
    phi_end = float((phi_start + dphi * n) % (2.0 * np.pi))
    return phi, phi_end


def compute_gains(
    volume: float,
    high_mix_volume: float | np.ndarray,
    mod_depth: float | np.ndarray,
) -> tuple[float | np.ndarray, float | np.ndarray]:
    low_mix = 1.0 - high_mix_volume
    denominator = low_mix + high_mix_volume * (1.0 + mod_depth)
    normalize = 1.0 / np.where(denominator > 0.0, denominator, 1.0)
    return volume * low_mix * normalize, volume * high_mix_volume * normalize


def render_binaural(
    phi_carrier: np.ndarray,
    phi_beat: np.ndarray,
    amplitude: float | np.ndarray,
    iso_depth: float,
) -> tuple[np.ndarray, np.ndarray]:
    return amplitude * np.sin(phi_carrier - phi_beat), amplitude * np.sin(
        phi_carrier + phi_beat
    )


def render_iso(
    phi_carrier: np.ndarray,
    phi_pulse: np.ndarray,
    amplitude: float | np.ndarray,
    iso_depth: float,
) -> tuple[np.ndarray, np.ndarray]:
    pulse = (1.0 - iso_depth) + iso_depth * 0.5 * (1.0 + np.sin(phi_pulse))
    mono = amplitude * pulse * np.sin(phi_carrier)
    return mono, mono.copy()


MODES: dict[str, ModeSpec] = {
    "binaural": ModeSpec(renderer=render_binaural, beat_scale=0.5),
    "iso": ModeSpec(renderer=render_iso, beat_scale=1.0),
}


def _build_pink_kernel(sample_rate: int, taps: int = 4096) -> np.ndarray:
    freqs = np.fft.rfftfreq(taps, d=1.0 / sample_rate)
    # 1 / sqrt(f) amplitude response yields 1 / f power spectral density
    mag = 1.0 / np.sqrt(np.maximum(freqs, 20.0))
    kernel = np.fft.fftshift(np.fft.irfft(mag, n=taps)) * np.hanning(taps)
    # Normalize RMS to 0.25 so ~99.99% of peaks remain inside [-1, 1] at volume=1.0
    kernel *= 0.25 / np.sqrt(np.sum(kernel**2))
    return kernel


class PinkNoiseGenerator:
    def __init__(
        self,
        sample_rate: int,
        *,
        taps: int = 4096,
        seed: int | None = None,
    ) -> None:
        self.kernel = _build_pink_kernel(sample_rate, taps)
        self.taps = taps
        self.rng = np.random.default_rng(seed)
        self.tail = np.zeros((taps - 1, 2), dtype=np.float64)
        # Warm up the overlap-add tail so sample 0 starts in steady state
        self.generate(taps - 1)

    def process_white(self, white: np.ndarray) -> np.ndarray:
        n = len(white)
        if n == 0:
            return np.empty((0, 2), dtype=np.float64)

        total_len = n + self.taps - 1
        fft_len = 1 << (total_len - 1).bit_length()
        spectrum_k = np.fft.rfft(self.kernel, n=fft_len)[:, np.newaxis]
        spectrum_x = np.fft.rfft(white, n=fft_len, axis=0)
        conv = np.fft.irfft(spectrum_x * spectrum_k, n=fft_len, axis=0)[:total_len]

        conv[: self.taps - 1] += self.tail
        out = conv[:n]
        self.tail = conv[n:].copy()
        return out

    def generate(self, n: int) -> np.ndarray:
        if n == 0:
            return np.empty((0, 2), dtype=np.float64)
        white = self.rng.standard_normal((n, 2))
        return self.process_white(white)
