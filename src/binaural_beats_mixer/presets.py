from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

from .models import SegmentConfig, validate_segment_keys

PRESETS: dict[str, dict[str, Any]] = {
    # Simple presets
    "epsilon": {"beat_freq": 0.5},
    "delta": {"beat_freq": 2.0},
    "deep-theta": {"beat_freq": 4.5},
    "theta": {"beat_freq": 6.0},
    "schumann": {"beat_freq": 7.83},
    "alpha": {"beat_freq": 10.0},
    "smr": {"beat_freq": 14.0},
    "beta": {"beat_freq": 20.0},
    "gamma": {"beat_freq": 40.0},
    # CFC presets (high >= 3x low beat)
    "delta-theta": {
        "beat_freq": 2.0,
        "high_beat_or_freq": 6.0,
        "high_mode": "binaural",
        "high_mix_volume": 0.3,
        "phase_offset": 0.0,
    },
    "delta-alpha": {
        "beat_freq": 2.0,
        "high_beat_or_freq": 10.0,
        "high_mode": "binaural",
        "high_mix_volume": 0.3,
        "phase_offset": 0.0,
    },
    "delta-gamma": {
        "beat_freq": 2.0,
        "high_beat_or_freq": 40.0,
        "high_mode": "iso",
        "high_mix_volume": 0.1,
        "phase_offset": 180.0,
    },
    "theta-beta": {
        "beat_freq": 6.0,
        "high_beat_or_freq": 18.0,
        "high_mode": "binaural",
        "high_mix_volume": 0.5,
        "phase_offset": 0.0,
    },
    "theta-gamma": {
        "beat_freq": 6.0,
        "high_beat_or_freq": 40.0,
        "high_mode": "iso",
        "high_mix_volume": 0.1,
        "phase_offset": 180.0,
    },
    "theta-gamma-sync": {
        "beat_freq": 6.0,
        "high_beat_or_freq": 36.0,
        "high_mode": "iso",
        "high_mix_volume": 0.15,
        "phase_offset": 180.0,
    },
    "alpha-gamma": {
        "beat_freq": 10.0,
        "high_beat_or_freq": 40.0,
        "high_mode": "iso",
        "high_mix_volume": 0.5,
        "phase_offset": 0.0,
    },
    "smr-gamma": {
        "beat_freq": 14.0,
        "high_beat_or_freq": 42.0,
        "high_mode": "iso",
        "high_mix_volume": 0.3,
        "phase_offset": 0.0,
    },
}


def resolve_segment_config(
    preset_name: str | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> SegmentConfig:

    merged: dict[str, Any] = asdict(SegmentConfig())

    if preset_name is not None:
        if preset_name not in PRESETS:
            valid = ", ".join(PRESETS)
            raise ValueError(f"Unknown preset {preset_name!r}. Available: {valid}")
        merged.update(PRESETS[preset_name])

    if overrides:
        validate_segment_keys(overrides, context="overrides")
        for key, value in overrides.items():
            if value is not None:
                merged[key] = value

    return SegmentConfig(**merged)
