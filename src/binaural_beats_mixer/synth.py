from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np

from .models import CHUNK_SIZE, SegmentConfig, SessionConfig
from .modes import MODES
from .shapes import SHAPES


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
    volume: float | np.ndarray,
    high_mix_volume: float | np.ndarray,
    mod_depth: float | np.ndarray,
) -> tuple[float | np.ndarray, float | np.ndarray]:
    low_mix = 1.0 - high_mix_volume
    denominator = low_mix + high_mix_volume * (1.0 + mod_depth)
    normalize = 1.0 / np.where(denominator > 0.0, denominator, 1.0)
    return volume * low_mix * normalize, volume * high_mix_volume * normalize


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


@dataclass
class PhaseState:
    carrier_phase: float = 0.0
    beat_phase: float = 0.0
    high_carrier_phase: float = 0.0
    high_beat_phase: float = 0.0


@dataclass(frozen=True)
class _Segue:
    prev: SegmentConfig
    prev_params: SweptParams
    curr_params: SweptParams
    prev_gains: tuple[float | np.ndarray, float | np.ndarray]
    curr_gains: tuple[float | np.ndarray, float | np.ndarray]
    fade_out: np.ndarray
    fade_in: np.ndarray


@dataclass(frozen=True)
class SweptParams:
    carrier_freq: float | np.ndarray
    beat_freq: float | np.ndarray
    volume: float | np.ndarray
    high_mix_volume: float | np.ndarray
    mod_depth: float | np.ndarray
    pink_noise_volume: float | np.ndarray
    phase_offset: float | np.ndarray
    high_carrier_freq: float | np.ndarray
    high_beat_or_freq: float | np.ndarray
    low_iso_depth: float | np.ndarray
    high_iso_depth: float | np.ndarray


def _sweep_value(
    prev_val: float | None,
    curr_val: float | None,
    ratio: np.ndarray | None,
) -> float | np.ndarray:
    if curr_val is None:
        if prev_val is None or ratio is None:
            return 0.0
        return float(prev_val) * (1.0 - ratio)

    if prev_val is None or ratio is None or prev_val == curr_val:
        return float(curr_val)

    return float(prev_val) + (float(curr_val) - float(prev_val)) * ratio


def _held_params(segment: SegmentConfig) -> SweptParams:
    return SweptParams(
        carrier_freq=segment.carrier_freq,
        beat_freq=segment.beat_freq,
        volume=segment.volume,
        high_mix_volume=segment.effective_high_mix_volume,
        mod_depth=segment.mod_depth,
        pink_noise_volume=segment.pink_noise_volume,
        phase_offset=segment.phase_offset,
        high_carrier_freq=segment.high_carrier_freq,
        high_beat_or_freq=segment.high_beat_or_freq or 0.0,
        low_iso_depth=segment.effective_low_iso_depth,
        high_iso_depth=segment.effective_high_iso_depth,
    )


def _segue_weights(
    chunk_start: int, chunk_end: int, cross_sample_num: int
) -> tuple[np.ndarray, np.ndarray]:
    ratio = np.clip(
        np.arange(chunk_start, chunk_end) / max(cross_sample_num, 1), 0.0, 1.0
    )
    first_half = np.clip(ratio * 2.0, 0.0, 1.0)
    second_half = np.clip(ratio * 2.0 - 1.0, 0.0, 1.0)
    fade_out = 0.5 * (1.0 + np.cos(np.pi * first_half))
    fade_in = 0.5 * (1.0 - np.cos(np.pi * second_half))
    return fade_out, fade_in


def _segue_freq(
    prev_val: float,
    curr_val: float,
    chunk_start: int,
    chunk_end: int,
    cross_sample_num: int,
) -> np.ndarray:
    half = max(cross_sample_num // 2, 1)
    return np.where(
        np.arange(chunk_start, chunk_end) < half, float(prev_val), float(curr_val)
    )


def _old_color_weights(
    chunk_start: int, chunk_end: int, cross_sample_num: int
) -> np.ndarray:
    ratio = np.clip(
        np.arange(chunk_start, chunk_end) / max(cross_sample_num, 1), 0.0, 1.0
    )
    return 0.5 * (1.0 + np.cos(np.pi * ratio))


def _transition_noise_color(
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


def _swept_params(
    segment: SegmentConfig,
    prev_segment: SegmentConfig | None,
    chunk_start: int,
    chunk_end: int,
    crossfade_time: float,
    sample_rate: int,
) -> SweptParams:
    cross_sample_num = int(crossfade_time * sample_rate)

    # Only allocate a ramp vector when inside the crossfade window
    if (
        prev_segment is not None
        and cross_sample_num > 0
        and chunk_start < cross_sample_num
    ):
        ratio: np.ndarray | None = np.clip(
            np.arange(chunk_start, chunk_end) / cross_sample_num,
            0.0,
            1.0,
        )
    else:
        ratio = None

    def sweep(getter: Callable[[SegmentConfig], float | None]) -> float | np.ndarray:
        return _sweep_value(
            getter(prev_segment) if prev_segment else None,
            getter(segment),
            ratio,
        )

    # High-layer character params only sweep between two CFC segments. Otherwise
    # the layer holds whichever side is actually audible while its mix fades:
    # emerging at its target character (non-CFC -> CFC) or dying with its own
    # character (CFC -> non-CFC) instead of gliding from/to inert defaults.
    prev_cfc_segment = (
        prev_segment
        if prev_segment is not None and prev_segment.is_cross_freq_coupled
        else None
    )
    curr_is_cfc = segment.is_cross_freq_coupled

    def sweep_high(
        getter: Callable[[SegmentConfig], float | None],
    ) -> float | np.ndarray:
        prev_value = getter(prev_cfc_segment) if prev_cfc_segment else None
        curr_value = getter(segment) if curr_is_cfc else prev_value
        return _sweep_value(prev_value, curr_value, ratio)

    # Iso pulse depth only sweeps while the layer pulses on both sides of the
    # transition; a binaural side's depth is inert, so the current value is held.
    prev_low_iso_segment = (
        prev_segment
        if prev_segment is not None and prev_segment.low_mode == "iso"
        else None
    )
    prev_high_iso_segment = (
        prev_cfc_segment
        if prev_cfc_segment is not None and prev_cfc_segment.high_mode == "iso"
        else None
    )

    return SweptParams(
        carrier_freq=sweep(lambda s: s.carrier_freq),
        beat_freq=sweep(lambda s: s.beat_freq),
        volume=sweep(lambda s: s.volume),
        high_mix_volume=sweep(lambda s: s.effective_high_mix_volume),
        mod_depth=sweep_high(lambda s: s.mod_depth),
        pink_noise_volume=sweep(lambda s: s.pink_noise_volume),
        phase_offset=sweep_high(lambda s: s.phase_offset),
        high_carrier_freq=sweep_high(lambda s: s.high_carrier_freq),
        high_beat_or_freq=sweep_high(lambda s: s.high_beat_or_freq),
        low_iso_depth=_sweep_value(
            prev_low_iso_segment.effective_low_iso_depth
            if prev_low_iso_segment
            else None,
            segment.effective_low_iso_depth,
            ratio,
        ),
        high_iso_depth=_sweep_value(
            prev_high_iso_segment.effective_high_iso_depth
            if prev_high_iso_segment
            else None,
            segment.effective_high_iso_depth,
            ratio,
        ),
    )


def _render_low_component(
    segment: SegmentConfig,
    depth: float | np.ndarray,
    phi_carrier: np.ndarray,
    phi_beat: np.ndarray,
    gain: float | np.ndarray,
) -> np.ndarray:
    spec = MODES[segment.low_mode]
    mod_phase = phi_beat * (2.0 * spec.beat_scale)
    shape = SHAPES[segment.low_pulse_shape]
    left, right = spec.renderer(phi_carrier, mod_phase, gain, depth, shape)
    return np.column_stack((left, right))


def _render_high_component(
    segment: SegmentConfig,
    params: SweptParams,
    phi_hc: np.ndarray,
    phi_hb: np.ndarray,
    phi_beat: np.ndarray,
    gain: float | np.ndarray,
) -> np.ndarray:
    # The envelope and the iso pulse are shaped independently: the envelope
    # uses high_envelope_shape (inheriting the pulse shape when unset) while
    # the iso pulse always uses high_pulse_shape. For the sine shape,
    # 2*shape(x + pi/2) - 1 reduces to cos(x), so the default is unchanged.
    shape = SHAPES[segment.high_pulse_shape]
    env_shape = SHAPES[segment.effective_high_envelope_shape]
    envelope_phase = 2.0 * phi_beat + np.deg2rad(params.phase_offset)
    envelope = 1.0 + params.mod_depth * (
        2.0 * env_shape(envelope_phase + np.pi / 2.0) - 1.0
    )

    spec = MODES[segment.high_mode]
    left, right = spec.renderer(
        phi_hc, phi_hb, gain * envelope, params.high_iso_depth, shape
    )
    return np.column_stack((left, right))


def _render_chunk_layers(
    segment: SegmentConfig,
    prev_segment: SegmentConfig | None,
    chunk_start: int,
    chunk_end: int,
    state: PhaseState,
    sample_rate: int,
    crossfade_time: float,
) -> tuple[np.ndarray, np.ndarray, float | np.ndarray]:
    n = chunk_end - chunk_start
    swept = _swept_params(
        segment, prev_segment, chunk_start, chunk_end, crossfade_time, sample_rate
    )
    cross_sample_num = int(crossfade_time * sample_rate)

    # A formula change cannot be smoothed by sweeping parameters, so the two
    # sides segue: the previous component dies over the window's first half,
    # the new one emerges over the second half. Compatible transitions keep
    # the single-component parameter sweep. Shape changes only count as a
    # formula change when the shape is actually rendered (iso); binaural
    # rendering ignores pulse shapes, so an inert shape change must not dip
    # the layer.
    window_prev = (
        prev_segment
        if prev_segment is not None
        and 0 < cross_sample_num
        and chunk_start < cross_sample_num
        else None
    )
    low_segue = window_prev is not None and (
        window_prev.low_mode != segment.low_mode
        or (
            segment.low_mode == "iso"
            and window_prev.low_pulse_shape != segment.low_pulse_shape
        )
    )
    high_segue = (
        window_prev is not None
        and window_prev.is_cross_freq_coupled
        and (
            window_prev.high_mode != segment.high_mode
            or window_prev.effective_high_envelope_shape
            != segment.effective_high_envelope_shape
            or (
                segment.high_mode == "iso"
                and window_prev.high_pulse_shape != segment.high_pulse_shape
            )
        )
    )

    segue: _Segue | None = None
    if (low_segue or high_segue) and window_prev is not None:
        fade_out, fade_in = _segue_weights(chunk_start, chunk_end, cross_sample_num)
        segue = _Segue(
            prev=window_prev,
            prev_params=_held_params(window_prev),
            curr_params=_held_params(segment),
            prev_gains=compute_gains(
                window_prev.volume,
                window_prev.effective_high_mix_volume,
                window_prev.mod_depth,
            ),
            curr_gains=compute_gains(
                segment.volume,
                segment.effective_high_mix_volume,
                segment.mod_depth,
            ),
            fade_out=fade_out,
            fade_in=fade_in,
        )

    # Clocks are advanced exactly once per chunk, in orchestration, so segue
    # components share them instead of double-advancing. The low beat clock is
    # the shared half-beat clock consumed by both layers (low mod phase and the
    # high layer's CFC envelope).
    if segue is not None and low_segue:
        carrier_freq_piece = _segue_freq(
            segue.prev.carrier_freq,
            segment.carrier_freq,
            chunk_start,
            chunk_end,
            cross_sample_num,
        )
        beat_freq_piece = _segue_freq(
            segue.prev.beat_freq,
            segment.beat_freq,
            chunk_start,
            chunk_end,
            cross_sample_num,
        )
    else:
        carrier_freq_piece = swept.carrier_freq
        beat_freq_piece = swept.beat_freq

    phi_c, state.carrier_phase = accumulate_phase(
        state.carrier_phase, carrier_freq_piece, sample_rate, n
    )
    phi_b, state.beat_phase = accumulate_phase(
        state.beat_phase, beat_freq_piece * 0.5, sample_rate, n
    )

    if low_segue and segue is not None:
        low_stereo = _render_low_component(
            segue.prev,
            segue.prev_params.low_iso_depth,
            phi_c,
            phi_b,
            segue.prev_gains[0] * segue.fade_out,
        ) + _render_low_component(
            segment,
            segue.curr_params.low_iso_depth,
            phi_c,
            phi_b,
            segue.curr_gains[0] * segue.fade_in,
        )
    else:
        low_stereo = _render_low_component(
            segment,
            swept.low_iso_depth,
            phi_c,
            phi_b,
            compute_gains(swept.volume, swept.high_mix_volume, swept.mod_depth)[0],
        )

    high_gain = compute_gains(swept.volume, swept.high_mix_volume, swept.mod_depth)[1]

    if high_segue and segue is not None:
        high_audible = bool(
            np.any(segue.prev_gains[1] * segue.fade_out > 0.0)
            or np.any(segue.curr_gains[1] * segue.fade_in > 0.0)
        )
    else:
        high_audible = bool(np.any(high_gain > 0.0))

    if high_audible:
        if high_segue and segue is not None:
            # The high beat clock scale is mode-dependent (binaural reads the
            # half-beat clock directly, iso pulses at the full rate), so each
            # half of the segue drives it at its own side's scale.
            half = max(cross_sample_num // 2, 1)
            # Both sides are cross-freq coupled here (a high segue requires
            # it), so the beat/freq values are non-None; the fallback value
            # only drives the clock for a side that is not rendered.
            prev_hb = float(segue.prev.high_beat_or_freq or 0.0)
            curr_hb = (
                float(segment.high_beat_or_freq or 0.0)
                if segment.is_cross_freq_coupled
                else prev_hb
            )
            hb_freq = np.where(
                np.arange(chunk_start, chunk_end) < half,
                prev_hb * MODES[segue.prev.high_mode].beat_scale,
                curr_hb * MODES[segment.high_mode].beat_scale,
            )
            hc_freq = _segue_freq(
                segue.prev.high_carrier_freq,
                segment.high_carrier_freq,
                chunk_start,
                chunk_end,
                cross_sample_num,
            )
        else:
            hc_freq = swept.high_carrier_freq
            hb_freq = swept.high_beat_or_freq * MODES[segment.high_mode].beat_scale

        phi_hc, state.high_carrier_phase = accumulate_phase(
            state.high_carrier_phase, hc_freq, sample_rate, n
        )
        phi_hb, state.high_beat_phase = accumulate_phase(
            state.high_beat_phase, hb_freq, sample_rate, n
        )

        if high_segue and segue is not None:
            high_stereo = _render_high_component(
                segue.prev,
                segue.prev_params,
                phi_hc,
                phi_hb,
                phi_b,
                segue.prev_gains[1] * segue.fade_out,
            )
            if segment.is_cross_freq_coupled:
                high_stereo = high_stereo + _render_high_component(
                    segment,
                    segue.curr_params,
                    phi_hc,
                    phi_hb,
                    phi_b,
                    segue.curr_gains[1] * segue.fade_in,
                )
        else:
            high_stereo = _render_high_component(
                segment, swept, phi_hc, phi_hb, phi_b, high_gain
            )
    else:
        high_stereo = np.zeros((n, 2), dtype=np.float64)

    return low_stereo, high_stereo, swept.pink_noise_volume


def _apply_edge_fades(
    chunk: np.ndarray,
    start: int,
    end: int,
    total_samples: int,
    fade_in: np.ndarray | None,
    fade_out: np.ndarray | None,
) -> None:
    if fade_in is not None:
        fade_n = len(fade_in)
        if start < fade_n:
            in_end = min(end, fade_n) - start
            chunk[:in_end] *= fade_in[start : start + in_end, np.newaxis]

    if fade_out is not None:
        fade_n = len(fade_out)
        out_start = total_samples - fade_n
        if end > out_start:
            local_s = max(0, out_start - start)
            fade_s = max(0, start - out_start)
            chunk[local_s:] *= fade_out[
                fade_s : fade_s + (end - start - local_s), np.newaxis
            ]


def synthesize(
    session: SessionConfig,
    chunk_size: int = CHUNK_SIZE,
    *,
    seed: int | None = None,
) -> Iterator[np.ndarray]:
    sample_rate = session.sample_rate
    segment_lengths = session.segment_lengths
    if any(length <= 0 for length in segment_lengths):
        raise ValueError("All segments must span at least 1 sample")

    total_samples = sum(segment_lengths)
    fade_sample_number = min(int(session.fade_time * sample_rate), total_samples // 2)
    fade_in = (
        0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_sample_number)))
        if fade_sample_number > 0
        else None
    )
    fade_out = (
        0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_sample_number)))
        if fade_sample_number > 0
        else None
    )

    has_noise = any(s.pink_noise_volume > 0.0 for s in session.segments)
    noise_gen = (
        PinkNoiseGenerator(
            sample_rate, seed=seed, exponent=session.segments[0].noise_exponent
        )
        if has_noise
        else None
    )

    state = PhaseState()
    global_offset = 0
    cross_sample_num = int(session.crossfade_time * sample_rate)

    for i, (segment, segment_length) in enumerate(
        zip(session.segments, segment_lengths)
    ):
        prev_segment = session.segments[i - 1] if i > 0 else None
        if noise_gen is not None:
            _transition_noise_color(
                noise_gen, prev_segment, segment, session.crossfade_time
            )
        for chunk_start in range(0, segment_length, chunk_size):
            chunk_end = min(chunk_start + chunk_size, segment_length)
            low_stereo, high_stereo, pink_noise_volume = _render_chunk_layers(
                segment,
                prev_segment,
                chunk_start,
                chunk_end,
                state,
                sample_rate,
                session.crossfade_time,
            )
            chunk = low_stereo + high_stereo

            if noise_gen is not None and np.any(pink_noise_volume > 0.0):
                blend: float | np.ndarray | None = None
                if noise_gen.blending and chunk_start < cross_sample_num:
                    blend = _old_color_weights(chunk_start, chunk_end, cross_sample_num)
                noise = noise_gen.generate(len(chunk), blend)
                gain = (
                    pink_noise_volume[:, np.newaxis]
                    if isinstance(pink_noise_volume, np.ndarray)
                    else pink_noise_volume
                )
                chunk += noise * gain

            global_start = global_offset + chunk_start
            global_end = global_offset + chunk_end
            _apply_edge_fades(
                chunk,
                global_start,
                global_end,
                total_samples,
                fade_in,
                fade_out,
            )
            yield chunk
        global_offset += segment_length


def render_segment_window(
    session: SessionConfig,
    segment_index: int,
    segment_start: int,
    segment_end: int,
) -> tuple[np.ndarray, np.ndarray]:
    segment = session.segments[segment_index]
    prev_segment = session.segments[segment_index - 1] if segment_index > 0 else None
    segment_sample_num = session.segment_lengths[segment_index]
    segment_start = max(0, segment_start)
    segment_end = min(segment_sample_num, segment_end)
    low_stereo, high_stereo, _ = _render_chunk_layers(
        segment,
        prev_segment,
        segment_start,
        segment_end,
        PhaseState(),
        session.sample_rate,
        session.crossfade_time,
    )
    return low_stereo, high_stereo
