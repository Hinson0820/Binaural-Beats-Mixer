from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, fields

SAMPLE_RATE = 44100
CHUNK_SIZE = SAMPLE_RATE

VALID_MODES = ("binaural", "iso")
VALID_HIGH_MODES = VALID_MODES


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

    desc: str | None = None

    def __post_init__(self) -> None:
        _check_range("duration", self.duration, 0.0, low_inclusive=False)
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

        if self.low_mode not in VALID_MODES:
            raise ValueError(
                f"low_mode must be one of {VALID_MODES}, got {self.low_mode!r}"
            )
        if self.high_mode not in VALID_MODES:
            raise ValueError(
                f"high_mode must be one of {VALID_MODES}, got {self.high_mode!r}"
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


@dataclass(frozen=True)
class SessionConfig:
    segments: tuple[SegmentConfig, ...]
    sample_rate: int = SAMPLE_RATE
    fade_time: float = 0.5
    crossfade_time: float = 30.0

    def __post_init__(self) -> None:
        if not self.segments:
            raise ValueError("SessionConfig requires at least one segment")
        _check_range("sample_rate", self.sample_rate, 0, low_inclusive=False)
        _check_range("fade_time", self.fade_time, 0.0)
        _check_range("crossfade_time", self.crossfade_time, 0.0)


SEGMENT_FIELD_NAMES = frozenset(f.name for f in fields(SegmentConfig))


def validate_segment_keys(keys: Iterable[str], *, context: str = "") -> None:
    unknown = set(keys) - SEGMENT_FIELD_NAMES
    if unknown:
        keys_str = ", ".join(sorted(unknown))
        prefix = f"{context}: " if context else ""
        raise ValueError(f"{prefix}unknown segment parameter(s): {keys_str}")
