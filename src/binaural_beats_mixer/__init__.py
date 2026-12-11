from .models import CHUNK_SIZE, SAMPLE_RATE, SegmentConfig, SessionConfig
from .presets import PRESETS, resolve_segment_config

__all__ = [
    "CHUNK_SIZE",
    "PRESETS",
    "SAMPLE_RATE",
    "SegmentConfig",
    "SessionConfig",
    "resolve_segment_config",
]


def main() -> None:
    print("Hello from binaural-beats-mixer!")
