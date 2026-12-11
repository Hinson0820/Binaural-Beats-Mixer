from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from .audio_io import write_wav
from .models import (
    SAMPLE_RATE,
    SEGMENT_FIELD_NAMES,
    VALID_MODES,
    SegmentConfig,
    SessionConfig,
)
from .presets import PRESETS, resolve_segment_config
from .session import load_session
from .synth import synthesize
from .visualize import plot_visualize


def build_parser() -> argparse.ArgumentParser:
    segment = SegmentConfig()
    parser = argparse.ArgumentParser(description="Generate binaural beats")
    parser.add_argument(
        "-p",
        "--preset",
        dest="preset",
        choices=list(PRESETS.keys()),
        help="Preset (overrides --high-beat/--high-freq if preset includes it)",
    )
    parser.add_argument(
        "-c",
        "--carrier-freq",
        dest="carrier_freq",
        type=float,
        default=None,
        help=f"Center carrier frequency (Hz, default: {segment.carrier_freq})",
    )
    parser.add_argument(
        "-b",
        "--beat-freq",
        dest="beat_freq",
        type=float,
        default=None,
        help=f"Beat frequency (Hz, default: {segment.beat_freq})",
    )
    parser.add_argument(
        "-d",
        "--duration",
        dest="duration",
        type=float,
        default=None,
        help=f"Duration (seconds, default: {segment.duration})",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="binaural.wav",
        help="Output filename (saved in output/)",
    )
    parser.add_argument(
        "-v",
        "--volume",
        dest="volume",
        type=float,
        default=None,
        help=f"Amplitude 0-1 (default: {segment.volume})",
    )
    parser.add_argument(
        "-f",
        "--fade-time",
        dest="fade_time",
        type=float,
        default=0.5,
        help="Fade in/out duration (seconds, default: 0.5)",
    )
    parser.add_argument(
        "--high-beat-freq",
        "--high-freq",
        dest="high_beat_or_freq",
        type=float,
        default=None,
        help="High (nested) frequency for CFC mode (Hz)",
    )
    parser.add_argument(
        "--low-mode",
        dest="low_mode",
        choices=VALID_MODES,
        default=None,
        help=f"How the low layer is presented: binaural=binaural beat, iso=isochronic pulse (default: {segment.low_mode})",
    )
    parser.add_argument(
        "--high-mode",
        dest="high_mode",
        choices=VALID_MODES,
        default=None,
        help=f"How the high layer is presented: iso=isochronic pulse, binaural=binaural beat (default: {segment.high_mode})",
    )
    parser.add_argument(
        "--mod-depth",
        dest="mod_depth",
        type=float,
        default=None,
        help=f"Modulation depth 0-1 for CFC envelope (default: {segment.mod_depth})",
    )
    parser.add_argument(
        "--high-carrier-freq",
        dest="high_carrier_freq",
        type=float,
        default=None,
        help=f"Carrier frequency for the high layer (Hz, default: {segment.high_carrier_freq})",
    )
    parser.add_argument(
        "--high-mix-volume",
        dest="high_mix_volume",
        type=float,
        default=None,
        help=f"High layer mix ratio 0-1 — lower = quieter high part (default: {segment.high_mix_volume})",
    )
    parser.add_argument(
        "--iso-depth",
        dest="iso_depth",
        type=float,
        default=None,
        help=f"Isochronic pulse depth 0-1 — 1=fully mutes between pulses, 0=no pulse (default: {segment.iso_depth})",
    )
    parser.add_argument(
        "--low-iso-depth",
        dest="low_iso_depth",
        type=float,
        default=None,
        help="Override iso_depth for the low layer (0-1)",
    )
    parser.add_argument(
        "--high-iso-depth",
        dest="high_iso_depth",
        type=float,
        default=None,
        help="Override iso_depth for the high layer (0-1)",
    )
    parser.add_argument(
        "--phase-offset",
        dest="phase_offset",
        type=float,
        default=None,
        help=f"High layer envelope phase offset in degrees (0-360, default: {segment.phase_offset})",
    )
    parser.add_argument(
        "--pink-noise",
        dest="pink_noise_volume",
        type=float,
        default=None,
        help=f"Pink noise background level 0-1 (default: {segment.pink_noise_volume})",
    )
    parser.add_argument(
        "--session-file",
        dest="session_file",
        type=str,
        default=None,
        help="JSON session file with segment definitions",
    )
    parser.add_argument(
        "--crossfade",
        dest="crossfade_time",
        type=float,
        default=30.0,
        help="Transition sweep duration between segments in seconds (default: 30)",
    )
    parser.add_argument(
        "--visualize",
        dest="visualize",
        action="store_true",
        help="Generate waveform visualization PNG",
    )
    return parser


def _format_segment_label(segment: SegmentConfig) -> str:
    mode_name = "iso pulse" if segment.low_mode == "iso" else "binaural beat"
    label = f"{mode_name} @ {segment.beat_freq} Hz"
    if segment.is_cross_freq_coupled:
        if segment.high_mode == "iso":
            label += (
                f" + iso CFC @ {segment.high_beat_or_freq} Hz "
                f"(iso-depth {segment.iso_depth}, mod-depth {segment.mod_depth}"
            )
        else:
            label += f" + binaural CFC @ {segment.high_beat_or_freq} Hz (depth {segment.mod_depth}"
        if segment.phase_offset:
            label += f", phase-offset {segment.phase_offset} deg"
        label += ")"
        if segment.pink_noise_volume > 0:
            label += f" + pink noise ({segment.pink_noise_volume})"
    return label


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    overrides = {
        key: getattr(args, key) for key in SEGMENT_FIELD_NAMES if hasattr(args, key)
    }

    try:
        base_config = resolve_segment_config(args.preset, overrides)

        if args.session_file:
            session = load_session(
                args.session_file,
                base_config,
                sample_rate=SAMPLE_RATE,
                fade_time=args.fade_time,
                crossfade_time=args.crossfade_time,
            )
            total_time = sum(s.duration for s in session.segments)
            descs = [s.desc or f"seg {i}" for i, s in enumerate(session.segments)]
            print(
                f"Generating {total_time}s session: {' → '.join(descs)} "
                f"(crossfade {session.crossfade_time}s)..."
            )
        else:
            label = _format_segment_label(base_config)
            segment = replace(base_config, desc=label)
            session = SessionConfig(
                segments=(segment,),
                sample_rate=SAMPLE_RATE,
                fade_time=args.fade_time,
                crossfade_time=0.0,
            )
            print(f"Generating {segment.duration}s {label}...")

        output_path = Path("output", args.output)
        write_wav(output_path, synthesize(session), session.sample_rate)
        print(f"Wrote {output_path}")

        if args.visualize:
            plot_visualize(output_path, session)
    except ValueError as exc:
        parser.error(str(exc))

    return 0
