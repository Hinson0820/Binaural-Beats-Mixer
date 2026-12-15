from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from .audio_io import read_audio
from .models import SessionConfig
from .synth import render_segment_window

if TYPE_CHECKING:
    from matplotlib.axes import Axes


def _envelope(signal: np.ndarray, carrier_freq: float, sample_rate: int) -> np.ndarray:
    carrier_period = max(int(sample_rate / max(carrier_freq, 1.0)), 1)
    kernel = np.ones(carrier_period) / carrier_period
    return np.convolve(np.abs(signal), kernel, mode="same") * (np.pi / 2.0)


def _plot_layer(
    ax: Axes,
    t: np.ndarray,
    signal: np.ndarray,
    env: np.ndarray,
    *,
    color: str,
    label: str,
    signal_lw: float,
    env_lw: float,
    env_style: str = "--",
    env_alpha: float = 1.0,
    env_label: str | None = None,
    fill: bool = False,
) -> None:
    if fill:
        ax.fill_between(t, -env, env, alpha=0.12, color="gray")
    ax.plot(t, signal, color=color, linewidth=signal_lw, alpha=0.4, label=label)
    ax.plot(
        t,
        env,
        color=color,
        linestyle=env_style,
        linewidth=env_lw,
        alpha=env_alpha,
        label=env_label,
    )
    ax.plot(
        t,
        -env,
        color=color,
        linestyle=env_style,
        linewidth=env_lw,
        alpha=env_alpha,
    )


def plot_visualize(wav_path: str | Path, session: SessionConfig) -> Path | None:
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not found — skipping visualization (pip install matplotlib)")
        return None

    wav_path = Path(wav_path)
    sample_rate = session.sample_rate
    segments = session.segments
    segment_lengths = session.segment_lengths
    segment_limits = np.cumsum([0, *segment_lengths])

    wav_data: np.ndarray | None = None

    fig, axes = plt.subplots(len(segments), 1, figsize=(12, 2 * len(segments)))
    if len(segments) == 1:
        axes = [axes]

    for i, seg in enumerate(segments):
        ax = axes[i]
        # The window picks an unpolluted stretch, so the segment's own
        # crossfade (which owns its head) decides where "usable" starts.
        crossfade_time = session.effective_crossfade_time(seg)
        usable_start = min(crossfade_time, seg.duration / 2.0) if i > 0 else 0.0
        local_center = usable_start + (seg.duration - usable_start) / 2.0
        half_window = 3.0 / (2.0 * max(seg.beat_freq, 0.1))

        local_low = max(0, int(sample_rate * (local_center - half_window)))
        local_high = min(
            segment_lengths[i], int(sample_rate * (local_center + half_window))
        )
        global_lo = int(segment_limits[i]) + local_low
        global_hi = int(segment_limits[i]) + local_high
        t = np.arange(global_lo, global_hi) / sample_rate

        if seg.effective_high_mix_volume > 0.0:
            lo_stereo, hi_stereo = render_segment_window(
                session, i, local_low, local_high
            )
            low_sum = lo_stereo[:, 0] + lo_stereo[:, 1]
            high_sum = hi_stereo[:, 0] + hi_stereo[:, 1]
            combined = low_sum + high_sum

            max_carrier = max(seg.carrier_freq, seg.high_carrier_freq)
            env_comb = _envelope(combined, max_carrier, sample_rate)
            _plot_layer(
                ax,
                t,
                combined,
                env_comb,
                color="black",
                label="L+R",
                signal_lw=0.5,
                env_lw=0.8,
                env_label="envelope",
                fill=True,
            )

            env_low = _envelope(low_sum, seg.carrier_freq, sample_rate)
            _plot_layer(
                ax,
                t,
                low_sum,
                env_low,
                color="blue",
                label="low",
                signal_lw=0.2,
                env_lw=0.4,
                env_alpha=0.4,
            )

            env_high = _envelope(high_sum, seg.high_carrier_freq, sample_rate)
            _plot_layer(
                ax,
                t,
                high_sum,
                env_high,
                color="red",
                label="high",
                signal_lw=0.2,
                env_lw=0.4,
                env_alpha=0.4,
            )
        else:
            if wav_data is None:
                wav_data, _ = read_audio(wav_path)
            signal = wav_data[global_lo:global_hi, 0] + wav_data[global_lo:global_hi, 1]
            env = _envelope(signal, seg.carrier_freq, sample_rate)
            _plot_layer(
                ax,
                t,
                signal,
                env,
                color="black",
                label="L+R",
                signal_lw=0.3,
                env_lw=0.8,
                env_label="envelope",
                fill=True,
            )

        title = session.segment_labels[i]
        parts = [f"beat={seg.beat_freq}Hz", f"carrier={seg.carrier_freq}Hz"]
        if seg.is_cross_freq_coupled:
            parts.append(f"{seg.high_mode} {seg.high_beat_or_freq}Hz")
        ax.set_title(f"{title} | {', '.join(parts)}", fontsize=10)
        ax.set_ylabel("Amplitude")
        ax.legend(loc="upper right", fontsize=8)
        ax.grid(True, alpha=0.3)

    axes[-1].set_xlabel("Time (s)")
    fig.tight_layout()
    viz_path = wav_path.with_name(f"{wav_path.stem}_viz.png")
    fig.savefig(viz_path, dpi=150)
    plt.close(fig)
    print(f"Wrote {viz_path}")
    return viz_path
