from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from .audio_io import write_audio
from .flags import build_parser
from .models import (
    DEFAULT_FADE_TIME,
    SAMPLE_RATE,
    SEGMENT_FIELD_NAMES,
    SegmentConfig,
    SessionConfig,
)
from .playback import play_chunks
from .synth import synthesize
from .visualize import plot_visualize


def get_key_overrides(args: argparse.Namespace) -> dict[str, float | str]:
    return {
        key: value
        for key in SEGMENT_FIELD_NAMES
        if (value := getattr(args, key, None)) is not None
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.play:
        # --play is an audition: it renders and plays, writing nothing
        if args.session_file:
            parser.error("--play cannot be combined with --session-file")
        if args.output:
            parser.error("--play does not write an output file; drop -o/--output")
        if args.visualize:
            parser.error("--visualize needs an output file; it cannot be combined with --play")

    key_overrides = get_key_overrides(args)

    try:
        if args.session_file:
            session = SessionConfig.load(
                args.session_file,
                key_overrides,
                preset_name=args.preset,
                fade_time=args.fade_time,
                crossfade_time=args.crossfade_time,
            )
            print(
                f"Generating {session.total_duration}s session: "
                f"{' → '.join(session.segment_labels)} "
                f"(crossfade {session.crossfade_time}s)..."
            )
            output_name = args.output or f"{Path(args.session_file).stem}.flac"
        else:
            base_segment_config = SegmentConfig.resolve(args.preset, key_overrides)
            label = base_segment_config.label
            segment = replace(base_segment_config, desc=label)
            session = SessionConfig(
                segments=(segment,),
                sample_rate=SAMPLE_RATE,
                fade_time=(
                    args.fade_time
                    if args.fade_time is not None
                    else DEFAULT_FADE_TIME
                ),
                crossfade_time=0.0,
            )
            print(f"Generating {segment.duration}s {label}...")
            output_name = args.output or "binaural.flac"

        if args.play:
            print(f"Playing {session.total_duration}s (not saved — use -o to write a file)...")
            play_chunks(synthesize(session), session.sample_rate)
        else:
            output_path = Path("output", output_name)
            write_audio(output_path, synthesize(session), session.sample_rate)
            print(f"Wrote {output_path}")

            if args.visualize:
                plot_visualize(output_path, session)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))

    return 0
