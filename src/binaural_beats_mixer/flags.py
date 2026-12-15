import argparse

from binaural_beats_mixer.models import (
    DEFAULT_CROSSFADE_TIME,
    DEFAULT_FADE_TIME,
    VALID_MODES,
    SegmentConfig,
    coerce_noise_exponent,
)
from binaural_beats_mixer.presets import PRESETS
from binaural_beats_mixer.shapes import VALID_SHAPES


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
        "-b",
        "--beat-freq",
        dest="beat_freq",
        type=float,
        default=None,
        help=f"Beat frequency (Hz, default: {segment.beat_freq})",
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
        "-d",
        "--duration",
        dest="duration",
        type=float,
        default=None,
        help=f"Duration (seconds, default: {segment.duration})",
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
        "-o",
        "--output",
        default=None,
        help="Output filename in output/ — '.wav' or '.flac' extension picks the format (default: <session-file-stem>.flac, or binaural.flac)",
    )
    parser.add_argument(
        "-f",
        "--fade-time",
        dest="fade_time",
        type=float,
        default=None,
        help=f"Fade in/out duration in seconds (default: {DEFAULT_FADE_TIME})",
    )
    parser.add_argument(
        "--pink-noise",
        dest="pink_noise_volume",
        type=float,
        default=None,
        help=f"Background noise level 0-1 (default: {segment.pink_noise_volume})",
    )
    parser.add_argument(
        "--noise-exponent",
        dest="noise_exponent",
        type=coerce_noise_exponent,
        default=None,
        help="Background noise color, exponent 0-3: 0=white, 1=pink, 2=brown — names accepted (default: 1)",
    )
    parser.add_argument(
        "--low-mode",
        dest="low_mode",
        choices=VALID_MODES,
        default=None,
        help=f"How the low layer is presented: binaural=binaural beat, iso=isochronic pulse (default: {segment.low_mode})",
    )
    parser.add_argument(
        "--iso-depth",
        dest="iso_depth",
        type=float,
        default=None,
        help=f"Isochronic pulse depth 0-1 — 1=fully mutes between pulses, 0=no pulse (default: {segment.iso_depth})",
    )
    parser.add_argument(
        "--session-file",
        dest="session_file",
        type=str,
        default=None,
        help="YAML (or JSON) session file with segment definitions",
    )
    parser.add_argument(
        "--crossfade",
        dest="crossfade_time",
        type=float,
        default=None,
        help=f"Transition sweep duration between segments in seconds (default: {DEFAULT_CROSSFADE_TIME})",
    )
    parser.add_argument(
        "--visualize",
        dest="visualize",
        action="store_true",
        help="Generate waveform visualization PNG",
    )
    parser.add_argument(
        "--play",
        dest="play",
        action="store_true",
        help="Play the result instead of writing an output file (single-segment mode only)",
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
        "--phase-offset",
        dest="phase_offset",
        type=float,
        default=None,
        help=f"High layer envelope phase offset in degrees (0-360, default: {segment.phase_offset})",
    )
    parser.add_argument(
        "--high-mode",
        dest="high_mode",
        choices=VALID_MODES,
        default=None,
        help=f"How the high layer is presented: iso=isochronic pulse, binaural=binaural beat (default: {segment.high_mode})",
    )
    parser.add_argument(
        "--low-pulse-shape",
        dest="low_pulse_shape",
        choices=VALID_SHAPES,
        default=None,
        help="Isochronic pulse shape for the low layer (default: sine)",
    )
    parser.add_argument(
        "--high-pulse-shape",
        dest="high_pulse_shape",
        choices=VALID_SHAPES,
        default=None,
        help="Isochronic pulse shape for the high layer (default: sine)",
    )
    parser.add_argument(
        "--high-envelope-shape",
        dest="high_envelope_shape",
        choices=VALID_SHAPES,
        default=None,
        help="Shape of the high layer's CFC envelope (default: --high-pulse-shape)",
    )
    parser.add_argument(
        "--high-burst-period",
        dest="high_burst_period",
        type=float,
        default=None,
        help="Gate the high layer into periodic bursts: seconds between burst starts (default: off, continuous high layer)",
    )
    parser.add_argument(
        "--high-burst-duration",
        dest="high_burst_duration",
        type=float,
        default=None,
        help="Audible burst length in seconds when burst gating is on (default: 10)",
    )
    parser.add_argument(
        "--high-burst-fade",
        dest="high_burst_fade",
        type=float,
        default=None,
        help="Raised-cosine fade at each burst edge in seconds (default: 1)",
    )
    parser.add_argument(
        "--high-iso-depth",
        dest="high_iso_depth",
        type=float,
        default=None,
        help="Override iso_depth for the high layer (0-1)",
    )
    parser.add_argument(
        "--low-iso-depth",
        dest="low_iso_depth",
        type=float,
        default=None,
        help="Override iso_depth for the low layer (0-1)",
    )
    parser.add_argument(
        "--mod-depth",
        dest="mod_depth",
        type=float,
        default=None,
        help=f"Modulation depth 0-1 for CFC envelope (default: {segment.mod_depth})",
    )
    return parser
