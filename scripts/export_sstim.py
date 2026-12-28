"""Save frequency and duration metadata for one simple mixer segment."""

import argparse
from pathlib import Path

import sstim

from binaural_beats_mixer import PRESETS, SegmentConfig


def describe(segment: SegmentConfig, base: str) -> sstim.Stimulus:
    """Describe the nominal tone pair or sinusoidal pulses, without playback."""
    if segment.is_cross_freq_coupled or segment.pink_noise_volume:
        raise ValueError("Expected one layer without background noise")
    if segment.beat_freq <= 0 or segment.carrier_freq <= 0 or segment.volume <= 0:
        raise ValueError("A positive rate, carrier and volume are required")

    stimulus = sstim.Stimulus(base, label=segment.label)
    signal = stimulus.signal(hz=segment.beat_freq, shape="sine")
    if segment.low_mode == "iso":
        if segment.low_pulse_shape != "sine" or segment.effective_low_iso_depth <= 0:
            raise ValueError("Expected sinusoidal pulses with nonzero depth")
        stimulus.channel(
            "Identical pulses in both ears",
            signal=signal,
            seconds=segment.duration,
            carrier_hz=segment.carrier_freq,
            modality="auditory",
            medium="air-conducted-sound",
            placement="ears",
            parameter="amplitude",
            mechanism="amplitude-modulation",
        )
    else:
        # render_binaural places the two tones symmetrically around the center.
        half = segment.beat_freq / 2
        if segment.carrier_freq <= half:
            raise ValueError("The left carrier must be positive")
        for ear, offset in (("left", -half), ("right", half)):
            stimulus.channel(
                f"{ear.title()} ear",
                signal=signal,
                seconds=segment.duration,
                carrier_hz=segment.carrier_freq + offset,
                modality="auditory",
                medium="air-conducted-sound",
                placement=f"ear-{ear}",
                parameter="frequency",
                mechanism="binaural-beat",
            )
    return stimulus


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New Turtle file (.ttl)")
    parser.add_argument(
        "--base", required=True, help="Unique stimulus URL ending in / or #"
    )
    parser.add_argument("-p", "--preset", choices=list(PRESETS))
    parser.add_argument("-b", "--beat-freq", type=float)
    parser.add_argument("-c", "--carrier-freq", type=float)
    parser.add_argument("-d", "--duration", type=float)
    parser.add_argument("--low-mode", choices=("binaural", "iso"))
    args = parser.parse_args()
    overrides = {
        "beat_freq": args.beat_freq,
        "carrier_freq": args.carrier_freq,
        "duration": args.duration,
        "low_mode": args.low_mode,
    }
    try:
        if args.output.exists() or args.output.suffix.lower() != ".ttl":
            parser.error("Choose a new .ttl file")
        segment = SegmentConfig.resolve(args.preset, overrides)
        stimulus = describe(segment, args.base)
        report = stimulus.validate(version="0.22.0")
        if not report.ok:
            parser.error(str(report))
        with args.output.open("x", encoding="utf-8") as output:
            output.write(stimulus.to_turtle())
    except (ValueError, OSError, sstim.SstimError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
