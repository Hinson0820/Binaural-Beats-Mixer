from __future__ import annotations

import numpy as np

from .models import SegmentConfig

# Streaming filtered-noise generation: a white stream convolved with a color
# kernel (exponent 0 = white, 1 = pink, 2 = brown). The color can change
# mid-session; the generator keeps the previous kernel and tail alive so the
# caller can crossfade two filterings of the same white stream (correlated,
# so loudness is preserved pointwise). This is a stateful streaming filter —
# unlike the position-addressed oscillators in synth.py, its state is private
# and it only answers "what do I emit next".


def _build_noise_kernel(
    sample_rate: int, taps: int = 4096, exponent: float = 1.0
) -> np.ndarray:
    freqs = np.fft.rfftfreq(taps, d=1.0 / sample_rate)
    # f^(-exponent/2) amplitude response yields f^(-exponent) power spectral density
    # (exponent 0 = white, 1 = pink, 2 = brown); floored to avoid DC blow-up
    mag = np.maximum(freqs, 20.0) ** (-exponent / 2.0)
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
        exponent: float = 1.0,
    ) -> None:
        self.sample_rate = sample_rate
        self.taps = taps
        self.exponent = exponent
        self.kernel = _build_noise_kernel(sample_rate, taps, exponent)
        self.rng = np.random.default_rng(seed)
        self.tail = np.zeros((taps - 1, 2), dtype=np.float64)
        # Color-transition state: the previous color's kernel and tail, kept
        # alive so a crossfade can blend two filterings of the same white
        # stream (correlated, so loudness is preserved pointwise).
        self.blend_kernel: np.ndarray | None = None
        self.blend_tail = np.zeros((taps - 1, 2), dtype=np.float64)
        # Warm up the overlap-add tail so sample 0 starts in steady state
        self.generate(taps - 1)

    @property
    def blending(self) -> bool:
        return self.blend_kernel is not None

    def set_exponent(self, exponent: float, *, blend: bool = False) -> None:
        # Swap the spectral kernel mid-stream (e.g. at a segment boundary).
        # With blend=True the previous kernel keeps running alongside the new
        # one so the caller can crossfade the two outputs instead of stepping.
        # Either way the overlap-add transient is buried in stochastic noise.
        if exponent == self.exponent:
            return
        if blend:
            self.blend_kernel = self.kernel
            self.blend_tail = self.tail
            # The new filter inherits the old tail (same convention as an
            # instant swap); it diverges as it processes fresh white noise.
            self.tail = self.tail.copy()
        else:
            self.blend_kernel = None
        self.kernel = _build_noise_kernel(self.sample_rate, self.taps, exponent)
        self.exponent = exponent

    def _overlap_add(
        self, white: np.ndarray, kernel: np.ndarray, tail: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        n = len(white)
        total_len = n + self.taps - 1
        fft_len = 1 << (total_len - 1).bit_length()
        spectrum_k = np.fft.rfft(kernel, n=fft_len)[:, np.newaxis]
        spectrum_x = np.fft.rfft(white, n=fft_len, axis=0)
        conv = np.fft.irfft(spectrum_x * spectrum_k, n=fft_len, axis=0)[:total_len]

        conv[: self.taps - 1] += tail
        return conv[:n], conv[n:].copy()

    def process_white(
        self, white: np.ndarray, blend: float | np.ndarray | None = None
    ) -> np.ndarray:
        n = len(white)
        if n == 0:
            return np.empty((0, 2), dtype=np.float64)

        new_stream, self.tail = self._overlap_add(white, self.kernel, self.tail)
        old_kernel = self.blend_kernel
        if old_kernel is None:
            return new_stream
        if blend is None:
            # Transition window over (or superseded): retire the old color.
            self.blend_kernel = None
            return new_stream
        old_stream, self.blend_tail = self._overlap_add(
            white, old_kernel, self.blend_tail
        )
        # blend weights the PREVIOUS color (1 at the boundary, 0 at the end).
        weights = blend[:, np.newaxis] if isinstance(blend, np.ndarray) else blend
        return weights * old_stream + (1.0 - weights) * new_stream

    def generate(self, n: int, blend: float | np.ndarray | None = None) -> np.ndarray:
        if n == 0:
            return np.empty((0, 2), dtype=np.float64)
        white = self.rng.standard_normal((n, 2))
        return self.process_white(white, blend)


def old_color_weights(
    chunk_start: int, chunk_end: int, cross_sample_num: int
) -> np.ndarray:
    ratio = np.clip(
        np.arange(chunk_start, chunk_end) / max(cross_sample_num, 1), 0.0, 1.0
    )
    return 0.5 * (1.0 + np.cos(np.pi * ratio))


def transition_noise_color(
    gen: PinkNoiseGenerator,
    prev_segment: SegmentConfig | None,
    segment: SegmentConfig,
    crossfade_time: float,
) -> None:
    if segment.pink_noise_volume <= 0.0:
        return
    if prev_segment is None or prev_segment.pink_noise_volume <= 0.0:
        gen.set_exponent(segment.noise_exponent)
        return
    gen.set_exponent(segment.noise_exponent, blend=crossfade_time > 0.0)
