from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from .models import CHUNK_SIZE, SegmentConfig, SessionConfig
from .modes import MODES
from .noise import PinkNoiseGenerator, old_color_weights, transition_noise_color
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


class Gains(NamedTuple):
    """Normalized layer gains from compute_gains, addressable by name."""

    low: float | np.ndarray
    high: float | np.ndarray


def compute_gains(
    volume: float | np.ndarray,
    high_mix_volume: float | np.ndarray,
    mod_depth: float | np.ndarray,
) -> Gains:
    low_mix = 1.0 - high_mix_volume
    denominator = low_mix + high_mix_volume * (1.0 + mod_depth)
    normalize = 1.0 / np.where(denominator > 0.0, denominator, 1.0)
    return Gains(volume * low_mix * normalize, volume * high_mix_volume * normalize)


@dataclass
class PhaseState:
    carrier_phase: float = 0.0
    beat_phase: float = 0.0
    high_carrier_phase: float = 0.0
    high_beat_phase: float = 0.0


@dataclass(frozen=True)
class TransitionPlan:
    """How one chunk hands over from the previous segment: which layers
    formula-change into a segue versus merely sweep parameters, both sides'
    held params and gains, and the crossfade weights. A pure decision — no
    DSP — so the transition rules can be reasoned about (and tested) without
    rendering anything."""

    prev: SegmentConfig
    prev_params: SweptParams
    curr_params: SweptParams
    prev_gains: Gains
    curr_gains: Gains
    fade_out: np.ndarray
    fade_in: np.ndarray
    low_segue: bool
    high_segue: bool

    @property
    def prev_gated(self) -> bool:
        """Whether the previous side ends its segment burst-gated. Its final
        burst is truncated to land at gate 0 on the boundary, so a segue has
        nothing left to fade out on that side."""
        return self.prev.high_burst_period is not None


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


def _swept_params(
    segment: SegmentConfig,
    prev_segment: SegmentConfig | None,
    chunk_start: int,
    chunk_end: int,
    cross_sample_num: int,
) -> SweptParams:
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


def _low_needs_segue(prev: SegmentConfig, curr: SegmentConfig) -> bool:
    """A formula change (mode, or a rendered pulse-shape change) cannot be
    smoothed by sweeping parameters, so the two sides segue. Shape changes
    only count when the shape is actually rendered (iso); binaural rendering
    ignores pulse shapes, so an inert shape change must not dip the layer."""
    return prev.low_mode != curr.low_mode or (
        curr.low_mode == "iso" and prev.low_pulse_shape != curr.low_pulse_shape
    )


def _high_needs_segue(prev: SegmentConfig, curr: SegmentConfig) -> bool:
    """High-layer segue triggers, mirroring the low layer: mode or (rendered)
    envelope shape changes segue; inert shape changes (binaural) do not. A
    previous side without a high layer has nothing to hand over."""
    return prev.is_cross_freq_coupled and (
        prev.high_mode != curr.high_mode
        or prev.effective_high_envelope_shape != curr.effective_high_envelope_shape
        or (curr.high_mode == "iso" and prev.high_pulse_shape != curr.high_pulse_shape)
    )


def _plan_transition(
    segment: SegmentConfig,
    prev_segment: SegmentConfig | None,
    chunk_start: int,
    chunk_end: int,
    cross_sample_num: int,
) -> TransitionPlan | None:
    """Decide how this chunk inherits from the previous segment, if at all.
    Returns None when the chunk sits entirely outside the crossfade window; a
    plan with both segue flags False is a pure parameter sweep. The weights
    are only consumed by segue rendering, but computing them unconditionally
    keeps the plan itself unconditional."""
    if prev_segment is None or cross_sample_num <= 0 or chunk_start >= cross_sample_num:
        return None

    fade_out, fade_in = _segue_weights(chunk_start, chunk_end, cross_sample_num)
    return TransitionPlan(
        prev=prev_segment,
        prev_params=_held_params(prev_segment),
        curr_params=_held_params(segment),
        prev_gains=compute_gains(
            prev_segment.volume,
            prev_segment.effective_high_mix_volume,
            prev_segment.mod_depth,
        ),
        curr_gains=compute_gains(
            segment.volume, segment.effective_high_mix_volume, segment.mod_depth
        ),
        fade_out=fade_out,
        fade_in=fade_in,
        low_segue=_low_needs_segue(prev_segment, segment),
        high_segue=_high_needs_segue(prev_segment, segment),
    )


def _is_high_audible(
    plan: TransitionPlan | None,
    high_gain: float | np.ndarray,
) -> bool:
    """Whether the high layer produces any nonzero sample in this chunk."""
    if plan is not None and plan.high_segue:
        # A burst-gated previous side sits at gate 0 at its own boundary (its
        # final burst is truncated to the segment end), so it cannot keep the
        # layer audible on its own.
        return bool(
            (not plan.prev_gated and np.any(plan.prev_gains.high * plan.fade_out > 0.0))
            or np.any(plan.curr_gains.high * plan.fade_in > 0.0)
        )
    return bool(np.any(high_gain > 0.0))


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


def _high_burst_gate(
    segment: SegmentConfig,
    segment_length: int,
    chunk_start: int,
    chunk_end: int,
    sample_rate: int,
) -> np.ndarray:
    """Raised-cosine burst gate for the high layer: 1 inside each burst, the
    familiar raised-cosine half-window shape at the edges, 0 between bursts.
    Bursts start at k * period; the final one is truncated so its fade-out
    lands exactly on the segment end (the gate is 0 at every segment
    boundary), and each segment's schedule starts from silence. The gate is a
    pure function of the sample position, so it is chunk-size invariant."""
    period = segment.high_burst_period
    if period is None:
        return np.ones(chunk_end - chunk_start, dtype=np.float64)

    duration = segment.high_burst_duration
    fade = segment.high_burst_fade
    t = np.arange(chunk_start, chunk_end) / sample_rate
    burst_start = np.floor(t / period) * period
    phase = t - burst_start

    # A burst still in flight at the segment end gets a shortened duration so
    # its ramp-out reaches 0 exactly at the boundary instead of hard-cutting.
    t_end = segment_length / sample_rate
    final_start = np.floor(t_end / period) * period
    truncated = final_start + duration > t_end
    in_final = (burst_start == final_start) & truncated
    dur = np.where(in_final, t_end - final_start, duration)

    if fade > 0.0:
        # min() of a ramp-in and a ramp-out raised cosine: 1 in the body, the
        # two ramps at the edges, and a smooth peak when the burst is shorter
        # than two fades. The ramp-out term also forces 0 at/after the burst
        # end, so no extra mask is needed.
        up = 0.5 * (1.0 - np.cos(np.pi * np.clip(phase / fade, 0.0, 1.0)))
        down = 0.5 * (1.0 - np.cos(np.pi * np.clip((dur - phase) / fade, 0.0, 1.0)))
        return np.minimum(up, down)
    return np.where(phase < dur, 1.0, 0.0)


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


def _render_low_layer(
    segment: SegmentConfig,
    swept: SweptParams,
    gains: Gains,
    plan: TransitionPlan | None,
    phi_c: np.ndarray,
    phi_b: np.ndarray,
) -> np.ndarray:
    """The low layer for one chunk: a formula change segues (the previous
    component dies over the window's first half, the current one emerges over
    the second), a parameter change sweeps, no change renders directly."""
    if plan is not None and plan.low_segue:
        return _render_low_component(
            plan.prev,
            plan.prev_params.low_iso_depth,
            phi_c,
            phi_b,
            plan.prev_gains.low * plan.fade_out,
        ) + _render_low_component(
            segment,
            plan.curr_params.low_iso_depth,
            phi_c,
            phi_b,
            plan.curr_gains.low * plan.fade_in,
        )
    return _render_low_component(segment, swept.low_iso_depth, phi_c, phi_b, gains.low)


def _render_high_layer(
    segment: SegmentConfig,
    swept: SweptParams,
    gains: Gains,
    plan: TransitionPlan | None,
    burst_gate: np.ndarray | None,
    phi_hc: np.ndarray,
    phi_hb: np.ndarray,
    phi_b: np.ndarray,
) -> np.ndarray:
    """The high layer for one chunk, assuming the caller established the chunk
    is audible (and advanced its clocks). The burst gate applies to the
    current segment's schedule only — including a segue's emerging side; a
    burst-gated dying side is skipped entirely (it ended its segment at
    gate 0)."""
    high_gain = gains.high
    if burst_gate is not None:
        high_gain = high_gain * burst_gate

    if plan is not None and plan.high_segue:
        high_stereo = np.zeros((len(phi_hc), 2), dtype=np.float64)
        if not plan.prev_gated:
            high_stereo = high_stereo + _render_high_component(
                plan.prev,
                plan.prev_params,
                phi_hc,
                phi_hb,
                phi_b,
                plan.prev_gains.high * plan.fade_out,
            )
        if segment.is_cross_freq_coupled:
            emerging_gain = plan.curr_gains.high * plan.fade_in
            if burst_gate is not None:
                emerging_gain = emerging_gain * burst_gate
            high_stereo = high_stereo + _render_high_component(
                segment,
                plan.curr_params,
                phi_hc,
                phi_hb,
                phi_b,
                emerging_gain,
            )
        return high_stereo

    return _render_high_component(segment, swept, phi_hc, phi_hb, phi_b, high_gain)


def _render_chunk_layers(
    segment: SegmentConfig,
    prev_segment: SegmentConfig | None,
    chunk_start: int,
    chunk_end: int,
    segment_length: int,
    state: PhaseState,
    sample_rate: int,
    crossfade_time: float,
) -> tuple[np.ndarray, np.ndarray, float | np.ndarray]:
    n = chunk_end - chunk_start
    # The crossfade window lives at the head of this segment, so a crossfade
    # longer than the segment is clamped to it (in samples, avoiding float
    # truncation at the boundary): the previous side still fades out by the
    # window's half — inside the segment — and the fade-in completes by the
    # segment end, so every boundary stays click-free.
    cross_sample_num = min(int(crossfade_time * sample_rate), segment_length)
    swept = _swept_params(
        segment, prev_segment, chunk_start, chunk_end, cross_sample_num
    )

    gains = compute_gains(swept.volume, swept.high_mix_volume, swept.mod_depth)
    plan = _plan_transition(
        segment, prev_segment, chunk_start, chunk_end, cross_sample_num
    )

    # Clocks are advanced exactly once per chunk, in orchestration, so segue
    # components share them instead of double-advancing. The low beat clock is
    # the shared half-beat clock consumed by both layers (low mod phase and the
    # high layer's CFC envelope).
    if plan is not None and plan.low_segue:
        carrier_freq_piece = _segue_freq(
            plan.prev.carrier_freq,
            segment.carrier_freq,
            chunk_start,
            chunk_end,
            cross_sample_num,
        )
        beat_freq_piece = _segue_freq(
            plan.prev.beat_freq,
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

    low_stereo = _render_low_layer(segment, swept, gains, plan, phi_c, phi_b)

    # Burst gating multiplies the high gain by the segment's schedule. The
    # gate is a pure function of the sample position, so gated output stays
    # chunk-size invariant; chunks entirely between bursts render silence.
    burst_gate: np.ndarray | None = None
    if segment.high_burst_period is not None:
        burst_gate = _high_burst_gate(
            segment, segment_length, chunk_start, chunk_end, sample_rate
        )
        high_gain = gains.high * burst_gate
    else:
        high_gain = gains.high
    high_audible = _is_high_audible(plan, high_gain)

    # The high clocks must advance for every chunk of a CFC segment — even
    # burst-silent or mix-silent ones — so the high phase stays a pure function
    # of position and gated output is chunk-size invariant. Freezing them in
    # silent chunks would make the resume phase depend on where chunk
    # boundaries fall (the oscillator analog of the noise-stream pause quirk).
    if high_audible or segment.is_cross_freq_coupled:
        if plan is not None and plan.high_segue:
            # The high beat clock scale is mode-dependent (binaural reads the
            # half-beat clock directly, iso pulses at the full rate), so each
            # half of the segue drives it at its own side's scale.
            half = max(cross_sample_num // 2, 1)
            # Both sides are cross-freq coupled here (a high segue requires
            # it), so the beat/freq values are non-None; the fallback value
            # only drives the clock for a side that is not rendered.
            prev_hb = float(plan.prev.high_beat_or_freq or 0.0)
            curr_hb = (
                float(segment.high_beat_or_freq or 0.0)
                if segment.is_cross_freq_coupled
                else prev_hb
            )
            hb_freq = np.where(
                np.arange(chunk_start, chunk_end) < half,
                prev_hb * MODES[plan.prev.high_mode].beat_scale,
                curr_hb * MODES[segment.high_mode].beat_scale,
            )
            hc_freq = _segue_freq(
                plan.prev.high_carrier_freq,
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

        high_stereo = (
            _render_high_layer(
                segment, swept, gains, plan, burst_gate, phi_hc, phi_hb, phi_b
            )
            if high_audible
            else np.zeros((n, 2), dtype=np.float64)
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

    for i, (segment, segment_length) in enumerate(
        zip(session.segments, segment_lengths)
    ):
        prev_segment = session.segments[i - 1] if i > 0 else None
        crossfade_time = session.effective_crossfade_time(segment)
        # Same clamp as the layer window in _render_chunk_layers, so the noise
        # color blend retires within the segment instead of overflowing past
        # its end when the crossfade overhangs.
        cross_sample_num = min(int(crossfade_time * sample_rate), segment_length)
        if noise_gen is not None:
            transition_noise_color(noise_gen, prev_segment, segment, crossfade_time)
        for chunk_start in range(0, segment_length, chunk_size):
            chunk_end = min(chunk_start + chunk_size, segment_length)
            low_stereo, high_stereo, pink_noise_volume = _render_chunk_layers(
                segment,
                prev_segment,
                chunk_start,
                chunk_end,
                segment_length,
                state,
                sample_rate,
                crossfade_time,
            )
            chunk = low_stereo + high_stereo

            if noise_gen is not None and np.any(pink_noise_volume > 0.0):
                blend: float | np.ndarray | None = None
                if noise_gen.blending and chunk_start < cross_sample_num:
                    blend = old_color_weights(chunk_start, chunk_end, cross_sample_num)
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
        segment_sample_num,
        PhaseState(),
        session.sample_rate,
        session.effective_crossfade_time(segment),
    )
    return low_stereo, high_stereo
