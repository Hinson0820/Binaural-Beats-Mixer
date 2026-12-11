from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .models import SAMPLE_RATE, SegmentConfig, SessionConfig, validate_segment_keys
from .presets import PRESETS


def load_session(
    path: str | Path,
    defaults: SegmentConfig | None = None,
    *,
    sample_rate: int = SAMPLE_RATE,
    fade_time: float = 0.5,
    crossfade_time: float = 30.0,
) -> SessionConfig:
    with open(path, encoding="utf-8") as session_file:
        raw_session = json.load(session_file)

    if not isinstance(raw_session, list):
        raise TypeError("Session JSON must be a list of segment objects")

    base_defaults: dict[str, Any] = asdict(defaults or SegmentConfig())
    segments: list[SegmentConfig] = []

    for i, entry in enumerate(raw_session):
        if not isinstance(entry, dict):
            raise TypeError(f"Segment {i} must be a JSON object")
        if "duration" not in entry:
            raise ValueError(f"Segment {i} missing 'duration'")

        entry_data = dict(entry)
        preset_name = entry_data.pop("preset", None)
        validate_segment_keys(entry_data, context=f"Segment {i}")

        merged = dict(base_defaults)
        if preset_name is not None:
            if not isinstance(preset_name, str) or preset_name not in PRESETS:
                valid = ", ".join(PRESETS)
                raise ValueError(
                    f"Segment {i}: unknown preset {preset_name!r}. Available: {valid}"
                )
            merged.update(PRESETS[preset_name])
            if merged.get("desc") is None:
                merged["desc"] = preset_name

        merged.update(entry_data)

        # Keep non-CFC segments silent on the high layer unless high_mix_volume is explicitly set
        if (
            merged.get("high_beat_or_freq") is None
            and "high_mix_volume" not in entry_data
        ) and (preset_name is None or "high_mix_volume" not in PRESETS[preset_name]):
            merged["high_mix_volume"] = 0.0

        try:
            segments.append(SegmentConfig(**merged))
        except ValueError as exc:
            raise ValueError(f"Segment {i}: {exc}") from exc

    return SessionConfig(
        segments=tuple(segments),
        sample_rate=sample_rate,
        fade_time=fade_time,
        crossfade_time=crossfade_time,
    )
