from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

import yaml

from .presets import PRESETS, get_preset
from .shapes import VALID_SHAPES

SAMPLE_RATE = 44100
CHUNK_SIZE = SAMPLE_RATE
DEFAULT_FADE_TIME = 0.5
DEFAULT_CROSSFADE_TIME = 30.0

SESSION_KEYS = frozenset({"defaults", "segments", "fade_time", "crossfade_time"})

VALID_MODES = ("binaural", "iso")
VALID_HIGH_MODES = VALID_MODES

NOISE_EXPONENT_ALIASES = {"white": 0.0, "pink": 1.0, "brown": 2.0, "red": 2.0}


def coerce_noise_exponent(value: Any) -> float:
    if isinstance(value, str):
        alias = NOISE_EXPONENT_ALIASES.get(value.strip().lower())
        if alias is None:
            valid = ", ".join(sorted(set(NOISE_EXPONENT_ALIASES)))
            raise ValueError(
                f"Unknown noise type {value!r}: use a number 0-3 or one of {valid}"
            )
        return alias
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"noise_exponent must be a number 0-3 or a noise name, got {value!r}"
        )
    return float(value)


def _check_range(
    name: str,
    value: float,
    low_value: float | None = None,
    high_value: float | None = None,
    *,
    low_inclusive: bool = True,
) -> None:
    if low_value is not None:
        if low_inclusive and value < low_value:
            raise ValueError(f"{name} must be >= {low_value}, got {value}")
        if not low_inclusive and value <= low_value:
            raise ValueError(f"{name} must be > {low_value}, got {value}")
    if high_value is not None and value > high_value:
        raise ValueError(f"{name} must be <= {high_value}, got {value}")


@dataclass(frozen=True)
class SegmentConfig:
    duration: float = 300.0
    # Crossfade applied at the head of THIS segment (transition from the
    # previous one). None falls back to the session-level crossfade_time.
    crossfade_time: float | None = None
    carrier_freq: float = 216.0
    beat_freq: float = 10.0
    low_mode: str = "binaural"
    volume: float = 0.01

    high_beat_or_freq: float | None = None
    high_mode: str = "binaural"
    mod_depth: float = 0.5
    high_carrier_freq: float = 432.0
    high_mix_volume: float = 0.2
    iso_depth: float = 0.9
    low_iso_depth: float | None = None
    high_iso_depth: float | None = None
    phase_offset: float = 0.0
    pink_noise_volume: float = 0.0
    noise_exponent: float = 1.0
    low_pulse_shape: str = "sine"
    high_pulse_shape: str = "sine"
    high_envelope_shape: str | None = None
    high_burst_period: float | None = None
    high_burst_duration: float = 10.0
    high_burst_fade: float = 1.0

    desc: str | None = None

    def __post_init__(self) -> None:
        _check_range("duration", self.duration, 0.0, low_inclusive=False)
        if self.crossfade_time is not None:
            _check_range("crossfade_time", self.crossfade_time, 0.0)
        _check_range("carrier_freq", self.carrier_freq, 0.0)
        _check_range("beat_freq", self.beat_freq, 0.0)
        _check_range("high_carrier_freq", self.high_carrier_freq, 0.0)
        if self.high_beat_or_freq is not None:
            _check_range("high_beat_or_freq", self.high_beat_or_freq, 0.0)
        _check_range("volume", self.volume, 0.0, 1.0)
        _check_range("mod_depth", self.mod_depth, 0.0, 1.0)
        _check_range("high_mix_volume", self.high_mix_volume, 0.0, 1.0)
        _check_range("iso_depth", self.iso_depth, 0.0, 1.0)
        if self.low_iso_depth is not None:
            _check_range("low_iso_depth", self.low_iso_depth, 0.0, 1.0)
        if self.high_iso_depth is not None:
            _check_range("high_iso_depth", self.high_iso_depth, 0.0, 1.0)
        _check_range("phase_offset", self.phase_offset, 0.0, 360.0)
        _check_range("pink_noise_volume", self.pink_noise_volume, 0.0, 1.0)
        _check_range("noise_exponent", self.noise_exponent, 0.0, 3.0)
        if self.high_burst_period is not None:
            _check_range(
                "high_burst_period", self.high_burst_period, 0.0, low_inclusive=False
            )
            _check_range(
                "high_burst_duration + 2 * high_burst_fade",
                self.high_burst_duration + 2.0 * self.high_burst_fade,
                high_value=self.high_burst_period,
            )
        _check_range(
            "high_burst_duration", self.high_burst_duration, 0.0, low_inclusive=False
        )
        _check_range("high_burst_fade", self.high_burst_fade, 0.0)

        if self.low_mode not in VALID_MODES:
            raise ValueError(
                f"low_mode must be one of {VALID_MODES}, got {self.low_mode!r}"
            )
        if self.high_mode not in VALID_MODES:
            raise ValueError(
                f"high_mode must be one of {VALID_MODES}, got {self.high_mode!r}"
            )
        if self.low_pulse_shape not in VALID_SHAPES:
            raise ValueError(
                f"low_pulse_shape must be one of {VALID_SHAPES}, "
                f"got {self.low_pulse_shape!r}"
            )
        if self.high_pulse_shape not in VALID_SHAPES:
            raise ValueError(
                f"high_pulse_shape must be one of {VALID_SHAPES}, "
                f"got {self.high_pulse_shape!r}"
            )
        if self.high_envelope_shape is not None:
            if self.high_envelope_shape not in VALID_SHAPES:
                raise ValueError(
                    f"high_envelope_shape must be one of {VALID_SHAPES}, "
                    f"got {self.high_envelope_shape!r}"
                )

    @property
    def is_cross_freq_coupled(self) -> bool:
        return self.high_beat_or_freq is not None and self.high_beat_or_freq > 0

    @property
    def effective_high_mix_volume(self) -> float:
        return self.high_mix_volume if self.is_cross_freq_coupled else 0.0

    @property
    def effective_low_iso_depth(self) -> float:
        return self.low_iso_depth if self.low_iso_depth is not None else self.iso_depth

    @property
    def effective_high_iso_depth(self) -> float:
        return (
            self.high_iso_depth if self.high_iso_depth is not None else self.iso_depth
        )

    @property
    def effective_high_envelope_shape(self) -> str:
        # The CFC envelope inherits the iso pulse's shape unless explicitly
        # overridden, mirroring the iso_depth / low_iso_depth fallback.
        return (
            self.high_envelope_shape
            if self.high_envelope_shape is not None
            else self.high_pulse_shape
        )

    @property
    def label(self) -> str:
        mode_name = "iso pulse" if self.low_mode == "iso" else "binaural beat"
        if self.low_mode == "iso" and self.low_pulse_shape != "sine":
            mode_name += f" ({self.low_pulse_shape})"
        label = f"{mode_name} @ {self.beat_freq} Hz"
        if self.is_cross_freq_coupled:
            if self.high_mode == "iso":
                label += (
                    f" + iso CFC @ {self.high_beat_or_freq} Hz "
                    f"(iso-depth {self.iso_depth}, mod-depth {self.mod_depth}"
                )
            else:
                label += f" + binaural CFC @ {self.high_beat_or_freq} Hz (depth {self.mod_depth}"
            if self.phase_offset:
                label += f", phase-offset {self.phase_offset} deg"
            label += ")"
            if self.pink_noise_volume > 0:
                label += f" + {self.noise_name} noise ({self.pink_noise_volume})"
            if self.high_burst_period is not None:
                label += (
                    f" + bursts ({self.high_burst_duration:g}s"
                    f"/{self.high_burst_period:g}s)"
                )
        return label

    @property
    def noise_name(self) -> str:
        names = {0.0: "white", 1.0: "pink", 2.0: "brown"}
        return names.get(self.noise_exponent, f"1/f^{self.noise_exponent:g}")

    @classmethod
    def resolve(
        cls,
        preset_name: str | None = None,
        overrides: Mapping[str, Any] | None = None,
        *,
        base: SegmentConfig | None = None,
    ) -> SegmentConfig:
        values: dict[str, Any] = {}
        if preset_name is not None:
            values.update(get_preset(preset_name))
        if overrides:
            values.update(
                {key: value for key, value in overrides.items() if value is not None}
            )
        return replace(base if base is not None else cls(), **values)


SEGMENT_FIELD_NAMES = frozenset(f.name for f in fields(SegmentConfig))


@dataclass(frozen=True)
class SessionConfig:
    segments: tuple[SegmentConfig, ...]
    sample_rate: int = SAMPLE_RATE
    fade_time: float = DEFAULT_FADE_TIME
    crossfade_time: float = DEFAULT_CROSSFADE_TIME

    def __post_init__(self) -> None:
        if not self.segments:
            raise ValueError("SessionConfig requires at least one segment")
        _check_range("sample_rate", self.sample_rate, 0, low_inclusive=False)
        _check_range("fade_time", self.fade_time, 0.0)
        _check_range("crossfade_time", self.crossfade_time, 0.0)

    @property
    def total_duration(self) -> float:
        return sum(segment.duration for segment in self.segments)

    @property
    def segment_lengths(self) -> tuple[int, ...]:
        return tuple(
            int(self.sample_rate * segment.duration) for segment in self.segments
        )

    @property
    def segment_labels(self) -> tuple[str, ...]:
        return tuple(
            segment.desc or f"seg {i}" for i, segment in enumerate(self.segments)
        )

    def effective_crossfade_time(self, segment: SegmentConfig) -> float:
        """Each segment owns the crossfade into itself; None defers to the
        session-level default (CLI flag / file value / builtin)."""
        return (
            segment.crossfade_time
            if segment.crossfade_time is not None
            else self.crossfade_time
        )

    @classmethod
    def load(
        cls,
        path: str | Path,
        overrides: Mapping[str, Any] | None = None,
        *,
        preset_name: str | None = None,
        sample_rate: int = SAMPLE_RATE,
        fade_time: float | None = None,
        crossfade_time: float | None = None,
    ) -> SessionConfig:
        # YAML parses JSON too, so both formats work with one loader
        with open(path, encoding="utf-8") as session_file:
            raw_session = yaml.safe_load(session_file)

        if isinstance(raw_session, list):
            # Bare list: legacy JSON-style schema, segments only
            raw_defaults: dict[str, Any] = {}
            raw_segments = raw_session
            file_fade_time: float | None = None
            file_crossfade_time: float | None = None
        elif isinstance(raw_session, dict):
            unknown = set(raw_session) - SESSION_KEYS
            if unknown:
                raise ValueError(
                    f"Unknown session key(s): {', '.join(sorted(map(str, unknown)))}"
                )
            raw_defaults = raw_session.get("defaults") or {}
            if not isinstance(raw_defaults, dict):
                raise TypeError("Session 'defaults' must be a mapping")
            validate_segment_keys(raw_defaults, context="Session defaults")
            if "noise_exponent" in raw_defaults:
                raw_defaults["noise_exponent"] = coerce_noise_exponent(
                    raw_defaults["noise_exponent"]
                )
            raw_segments = raw_session.get("segments")
            if raw_segments is None:
                raise ValueError("Session file missing 'segments'")
            file_fade_time = raw_session.get("fade_time")
            file_crossfade_time = raw_session.get("crossfade_time")
        else:
            raise TypeError(
                "Session file must be a list of segments or a mapping with 'segments'"
            )
        if not isinstance(raw_segments, list):
            raise TypeError("Session 'segments' must be a list")

        # Layering: builtins < preset < file defaults < CLI flags < per-entry values
        base = SegmentConfig.resolve(preset_name, raw_defaults)
        flag_overrides = {k: v for k, v in (overrides or {}).items() if v is not None}
        if flag_overrides:
            base = replace(base, **flag_overrides)

        fade = (
            fade_time
            if fade_time is not None
            else (
                file_fade_time
                if file_fade_time is not None
                else DEFAULT_FADE_TIME
            )
        )
        crossfade = (
            crossfade_time
            if crossfade_time is not None
            else (
                file_crossfade_time
                if file_crossfade_time is not None
                else DEFAULT_CROSSFADE_TIME
            )
        )

        segments: list[SegmentConfig] = []

        for i, entry in enumerate(raw_segments):
            if not isinstance(entry, dict):
                raise TypeError(f"Segment {i} must be a mapping")
            if "duration" not in entry:
                raise ValueError(f"Segment {i} missing 'duration'")

            entry_data = dict(entry)
            entry_preset = entry_data.pop("preset", None)
            validate_segment_keys(entry_data, context=f"Segment {i}")
            if "noise_exponent" in entry_data:
                try:
                    entry_data["noise_exponent"] = coerce_noise_exponent(
                        entry_data["noise_exponent"]
                    )
                except ValueError as exc:
                    raise ValueError(f"Segment {i}: {exc}") from exc

            if entry_preset is not None and (
                not isinstance(entry_preset, str) or entry_preset not in PRESETS
            ):
                valid = ", ".join(PRESETS)
                raise ValueError(
                    f"Segment {i}: unknown preset {entry_preset!r}. Available: {valid}"
                )

            try:
                segment = SegmentConfig.resolve(entry_preset, entry_data, base=base)
            except ValueError as exc:
                raise ValueError(f"Segment {i}: {exc}") from exc

            if entry_preset is not None and segment.desc is None:
                segment = replace(segment, desc=entry_preset)

            # Keep non-CFC segments silent on the high layer unless
            # high_mix_volume is explicitly set on the entry itself
            if (
                segment.high_beat_or_freq is None
                and "high_mix_volume" not in entry_data
                and (
                    entry_preset is None
                    or "high_mix_volume" not in PRESETS[entry_preset]
                )
            ):
                segment = replace(segment, high_mix_volume=0.0)

            segments.append(segment)

        return cls(
            segments=tuple(segments),
            sample_rate=sample_rate,
            fade_time=fade,
            crossfade_time=crossfade,
        )


def validate_segment_keys(keys: Iterable[str], *, context: str = "") -> None:
    unknown = set(keys) - SEGMENT_FIELD_NAMES
    if unknown:
        keys_str = ", ".join(sorted(unknown))
        prefix = f"{context}: " if context else ""
        raise ValueError(f"{prefix}unknown segment parameter(s): {keys_str}")
