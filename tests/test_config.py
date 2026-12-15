from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from binaural_beats_mixer.models import (
    SegmentConfig,
    SessionConfig,
    coerce_noise_exponent,
)


def test_resolve_preset_with_overrides() -> None:
    cfg = SegmentConfig.resolve(
        "theta-gamma",
        {"beat_freq": None, "volume": 0.05, "high_mode": "binaural"},
    )
    assert cfg.beat_freq == 6.0  # None override keeps preset value
    assert cfg.volume == 0.05
    assert cfg.high_mode == "binaural"


def test_invalid_segment_raises_value_error() -> None:
    with pytest.raises(ValueError, match="volume"):
        SegmentConfig(volume=1.5)

    with pytest.raises(ValueError, match="duration"):
        SegmentConfig(duration=0.0)

    with pytest.raises(ValueError, match="low_pulse_shape"):
        SegmentConfig(low_pulse_shape="spiky")

    with pytest.raises(ValueError, match="high_envelope_shape"):
        SegmentConfig(high_envelope_shape="blob")


def test_high_envelope_shape_falls_back_to_pulse_shape() -> None:
    assert SegmentConfig().effective_high_envelope_shape == "sine"
    assert (
        SegmentConfig(high_pulse_shape="drum").effective_high_envelope_shape
        == "drum"
    )
    assert (
        SegmentConfig(
            high_pulse_shape="drum", high_envelope_shape="sine"
        ).effective_high_envelope_shape
        == "sine"
    )


def test_high_burst_validation() -> None:
    # Inert defaults (no period set) are always valid
    SegmentConfig()

    with pytest.raises(ValueError, match="high_burst_period"):
        SegmentConfig(high_burst_period=0.0)
    with pytest.raises(ValueError, match="high_burst_duration"):
        SegmentConfig(high_burst_duration=0.0)
    with pytest.raises(ValueError, match="high_burst_fade"):
        SegmentConfig(high_burst_fade=-0.5)

    # duration + 2 * fade must fit within the period
    SegmentConfig(
        high_burst_period=10.0, high_burst_duration=8.0, high_burst_fade=1.0
    )
    with pytest.raises(ValueError, match=r"high_burst_duration \+ 2"):
        SegmentConfig(
            high_burst_period=10.0, high_burst_duration=9.0, high_burst_fade=1.0
        )


def test_per_segment_crossfade_validation() -> None:
    SegmentConfig(crossfade_time=None)
    SegmentConfig(crossfade_time=0.0)
    with pytest.raises(ValueError, match="crossfade_time"):
        SegmentConfig(crossfade_time=-0.5)


def test_load_validates_and_silences_non_cfc(tmp_path: Path) -> None:
    session_file = tmp_path / "session.json"
    session_file.write_text(
        json.dumps(
            [
                {"duration": 10, "beat_freq": 10},
                {"duration": 10, "beat_freq": 6, "high_beat_or_freq": 40},
            ]
        ),
        encoding="utf-8",
    )

    session = SessionConfig.load(session_file, {"high_mix_volume": 0.2})
    assert session.segments[0].effective_high_mix_volume == 0.0
    assert session.segments[1].effective_high_mix_volume == 0.2


def test_load_applies_defaults_block(tmp_path: Path) -> None:
    session_file = tmp_path / "session.yaml"
    session_file.write_text(
        yaml.safe_dump(
            {
                "defaults": {"volume": 0.05, "carrier_freq": 200.0},
                "segments": [
                    {"duration": 10, "beat_freq": 10},
                    {"duration": 10, "beat_freq": 6, "volume": 0.2},
                ],
            }
        ),
        encoding="utf-8",
    )

    session = SessionConfig.load(session_file)
    assert session.segments[0].volume == 0.05
    assert session.segments[0].carrier_freq == 200.0
    # Per-entry values beat the defaults block
    assert session.segments[1].volume == 0.2


def test_flags_override_defaults_block(tmp_path: Path) -> None:
    session_file = tmp_path / "session.yaml"
    session_file.write_text(
        yaml.safe_dump(
            {
                "defaults": {"volume": 0.05, "beat_freq": 8.0},
                "segments": [
                    {"duration": 10, "beat_freq": 10},
                    {"duration": 10},
                ],
            }
        ),
        encoding="utf-8",
    )

    session = SessionConfig.load(session_file, {"volume": 0.3})
    # Entry value beats the flag override
    assert session.segments[0].volume == 0.3
    assert session.segments[0].beat_freq == 10.0
    # Flag override beats the defaults block
    assert session.segments[1].volume == 0.3
    assert session.segments[1].beat_freq == 8.0


def test_session_level_fade_and_crossfade(tmp_path: Path) -> None:
    session_file = tmp_path / "session.yaml"
    session_file.write_text(
        yaml.safe_dump(
            {
                "fade_time": 2.0,
                "crossfade_time": 5.0,
                "segments": [{"duration": 10}],
            }
        ),
        encoding="utf-8",
    )

    session = SessionConfig.load(session_file)
    assert session.fade_time == 2.0
    assert session.crossfade_time == 5.0

    # CLI flags beat session-file values
    flagged = SessionConfig.load(session_file, fade_time=1.0, crossfade_time=3.0)
    assert flagged.fade_time == 1.0
    assert flagged.crossfade_time == 3.0


def test_per_segment_crossfade_precedence(tmp_path: Path) -> None:
    session_file = tmp_path / "session.yaml"
    session_file.write_text(
        yaml.safe_dump(
            {
                "crossfade_time": 0.5,
                "defaults": {"crossfade_time": 2.0},
                "segments": [
                    {"duration": 10},
                    {"duration": 10, "crossfade_time": 1.0},
                ],
            }
        ),
        encoding="utf-8",
    )

    session = SessionConfig.load(session_file)
    assert session.crossfade_time == 0.5
    # Per-entry beats the defaults block, which beats the session-level value
    assert session.segments[0].crossfade_time == 2.0
    assert session.segments[1].crossfade_time == 1.0
    assert session.effective_crossfade_time(session.segments[0]) == 2.0
    assert session.effective_crossfade_time(session.segments[1]) == 1.0


def test_noise_exponent_aliases(tmp_path: Path) -> None:
    assert coerce_noise_exponent("pink") == 1.0
    assert coerce_noise_exponent(" BROWN ") == 2.0
    assert coerce_noise_exponent("white") == 0.0
    assert coerce_noise_exponent(0) == 0.0
    assert coerce_noise_exponent(1.5) == 1.5
    with pytest.raises(ValueError, match="Unknown noise type"):
        coerce_noise_exponent("mauve")
    with pytest.raises(ValueError, match="noise_exponent"):
        coerce_noise_exponent(True)


def test_load_accepts_noise_exponent_names_and_numbers(tmp_path: Path) -> None:
    session_file = tmp_path / "session.yaml"
    session_file.write_text(
        yaml.safe_dump(
            {
                "defaults": {"noise_exponent": "brown"},
                "segments": [
                    {"duration": 10, "pink_noise_volume": 0.1},
                    {"duration": 10, "pink_noise_volume": 0.1, "noise_exponent": 0.5},
                ],
            }
        ),
        encoding="utf-8",
    )

    session = SessionConfig.load(session_file)
    assert session.segments[0].noise_exponent == 2.0
    # Per-entry numeric value beats the defaults-block name
    assert session.segments[1].noise_exponent == 0.5


def test_load_rejects_unknown_session_keys(tmp_path: Path) -> None:
    session_file = tmp_path / "session.yaml"
    session_file.write_text(
        yaml.safe_dump({"segmints": [{"duration": 10}]}), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="Unknown session key"):
        SessionConfig.load(session_file)

    session_file.write_text(
        yaml.safe_dump({"defaults": {"not_a_field": 1}, "segments": []}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown segment parameter"):
        SessionConfig.load(session_file)


def test_load_supports_preset_and_overrides(tmp_path: Path) -> None:
    session_file = tmp_path / "session_preset.json"
    session_file.write_text(
        json.dumps(
            [
                {"preset": "alpha", "duration": 60},
                {
                    "preset": "theta-gamma",
                    "duration": 120,
                    "volume": 0.15,
                    "high_mix_volume": 0.3,
                },
            ]
        ),
        encoding="utf-8",
    )

    session = SessionConfig.load(session_file)
    assert session.segments[0].beat_freq == 10.0
    assert session.segments[0].desc == "alpha"
    assert session.segments[0].effective_high_mix_volume == 0.0

    assert session.segments[1].beat_freq == 6.0
    assert session.segments[1].high_beat_or_freq == 40.0
    assert session.segments[1].volume == 0.15
    assert session.segments[1].high_mix_volume == 0.3


def test_load_rejects_unknown_preset(tmp_path: Path) -> None:
    session_file = tmp_path / "bad_preset.json"
    session_file.write_text(
        json.dumps([{"preset": "not-a-preset", "duration": 10}]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="unknown preset"):
        SessionConfig.load(session_file)
