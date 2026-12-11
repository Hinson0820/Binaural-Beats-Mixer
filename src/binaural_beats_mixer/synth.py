from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np

from .models import CHUNK_SIZE, SegmentConfig, SessionConfig
from .modes import (
    MODES,
    PinkNoiseGenerator,
    accumulate_phase,
    compute_gains,
)


@dataclass
class PhaseState:
    carrier_phase: float = 0.0
    beat_phase: float = 0.0
    high_carrier_phase: float = 0.0
    high_beat_phase: float = 0.0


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


def _render_chunk_layers(
    segment: SegmentConfig,
    prev_segment: SegmentConfig | None,
    segment_start: int,
    segment_end: int,
    state: PhaseState,
    sample_rate: int,
    crossfade_time: float,
) -> tuple[np.ndarray, np.ndarray, float | np.ndarray]:
    n = seg_n = segment_end - segment_start
    cross_sample_num = int(crossfade_time * sample_rate)

    # Only allocate a ramp vector when inside the crossfade window
    if (
        prev_segment is not None
        and cross_sample_num > 0
        and segment_start < cross_sample_num
    ):
        ratio: np.ndarray | None = np.clip(
            np.arange(segment_start, segment_end) / cross_sample_num,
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

    carrier_freq = sweep(lambda s: s.carrier_freq)
    beat_freq = sweep(lambda s: s.beat_freq)
    high_mix_volume = sweep(lambda s: s.effective_high_mix_volume)
    mod_depth = sweep(lambda s: s.mod_depth)
    pink_noise_volume = sweep(lambda s: s.pink_noise_volume)

    low_gain, high_gain = compute_gains(segment.volume, high_mix_volume, mod_depth)

    phi_c, state.carrier_phase = accumulate_phase(
        state.carrier_phase, carrier_freq, sample_rate, n
    )
    # Accumulate half-beat phase so 2 * phi_b always tracks full beat phase across modes
    phi_b, state.beat_phase = accumulate_phase(
        state.beat_phase, beat_freq * 0.5, sample_rate, n
    )

    low_spec = MODES[segment.low_mode]
    low_mod_phase = phi_b * (2.0 * low_spec.beat_scale)
    low_left, low_right = low_spec.renderer(
        phi_c, low_mod_phase, low_gain, segment.effective_low_iso_depth
    )
    low_stereo = np.column_stack((low_left, low_right))

    if not np.any(high_gain > 0.0):
        return (
            low_stereo,
            np.zeros((seg_n, 2), dtype=np.float64),
            pink_noise_volume,
        )

    phase_offset = sweep(lambda s: s.phase_offset)
    # Use accumulated beat phase (2 * phi_b) to stay phase-continuous across beat sweeps
    envelope = 1.0 + mod_depth * np.cos(2.0 * phi_b + np.deg2rad(phase_offset))

    high_carrier_freq = sweep(lambda s: s.high_carrier_freq)
    high_beat_or_freq = sweep(
        lambda s: s.high_beat_or_freq if s.is_cross_freq_coupled else None
    )

    high_spec = MODES[segment.high_mode]
    phi_hc, state.high_carrier_phase = accumulate_phase(
        state.high_carrier_phase, high_carrier_freq, sample_rate, n
    )
    phi_hb, state.high_beat_phase = accumulate_phase(
        state.high_beat_phase,
        high_beat_or_freq * high_spec.beat_scale,
        sample_rate,
        n,
    )

    high_left, high_right = high_spec.renderer(
        phi_hc, phi_hb, high_gain * envelope, segment.effective_high_iso_depth
    )
    return low_stereo, np.column_stack((high_left, high_right)), pink_noise_volume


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
    segment_lengths = [
        int(sample_rate * segment.duration) for segment in session.segments
    ]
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
    noise_gen = PinkNoiseGenerator(sample_rate, seed=seed) if has_noise else None

    state = PhaseState()
    global_offset = 0

    for i, (segment, segment_length) in enumerate(
        zip(session.segments, segment_lengths)
    ):
        prev_segment = session.segments[i - 1] if i > 0 else None
        for segment_start in range(0, segment_length, chunk_size):
            segment_end = min(segment_start + chunk_size, segment_length)
            low_stereo, high_stereo, pink_noise_volume = _render_chunk_layers(
                segment,
                prev_segment,
                segment_start,
                segment_end,
                state,
                sample_rate,
                session.crossfade_time,
            )
            chunk = low_stereo + high_stereo

            if noise_gen is not None and np.any(pink_noise_volume > 0.0):
                noise = noise_gen.generate(len(chunk))
                gain = (
                    pink_noise_volume[:, np.newaxis]
                    if isinstance(pink_noise_volume, np.ndarray)
                    else pink_noise_volume
                )
                chunk += noise * gain

            _apply_edge_fades(
                chunk,
                global_offset + segment_start,
                global_offset + segment_end,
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
    segment_sample_num = int(session.sample_rate * segment.duration)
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
