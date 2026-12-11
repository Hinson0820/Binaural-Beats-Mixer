from __future__ import annotations

import json
from pathlib import Path

import pytest

from binaural_beats_mixer.models import SegmentConfig
from binaural_beats_mixer.presets import resolve_segment_config
from binaural_beats_mixer.session import load_session


def test_resolve_preset_with_overrides() -> None:
    cfg = resolve_segment_config(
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


def test_load_session_validates_and_silences_non_cfc(tmp_path: Path) -> None:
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

    session = load_session(session_file, SegmentConfig(high_mix_volume=0.2))
    assert session.segments[0].effective_high_mix_volume == 0.0
    assert session.segments[1].effective_high_mix_volume == 0.2


def test_load_session_supports_preset_and_overrides(tmp_path: Path) -> None:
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

    session = load_session(session_file)
    assert session.segments[0].beat_freq == 10.0
    assert session.segments[0].desc == "alpha"
    assert session.segments[0].effective_high_mix_volume == 0.0

    assert session.segments[1].beat_freq == 6.0
    assert session.segments[1].high_beat_or_freq == 40.0
    assert session.segments[1].volume == 0.15
    assert session.segments[1].high_mix_volume == 0.3


def test_load_session_rejects_unknown_preset(tmp_path: Path) -> None:
    session_file = tmp_path / "bad_preset.json"
    session_file.write_text(
        json.dumps([{"preset": "not-a-preset", "duration": 10}]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="unknown preset"):
        load_session(session_file)
