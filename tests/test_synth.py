from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from binaural_beats_mixer.audio_io import read_wav, write_wav
from binaural_beats_mixer.cli import main
from binaural_beats_mixer.models import SegmentConfig, SessionConfig
from binaural_beats_mixer.modes import PinkNoiseGenerator
from binaural_beats_mixer.synth import render_segment_window, synthesize


def _render_all(session: SessionConfig, chunk_size: int) -> np.ndarray:
    return np.concatenate(list(synthesize(session, chunk_size=chunk_size)), axis=0)


def test_chunking_and_crossfade_are_chunk_size_invariant() -> None:
    seg1 = SegmentConfig(
        duration=2.0,
        carrier_freq=200.0,
        beat_freq=10.0,
        high_beat_or_freq=40.0,
        high_mode="iso",
        high_mix_volume=0.2,
    )
    seg2 = SegmentConfig(
        duration=2.0,
        carrier_freq=220.0,
        beat_freq=6.0,
        high_beat_or_freq=20.0,
        high_mode="binaural",
        high_mix_volume=0.4,
    )
    session = SessionConfig(
        segments=(seg1, seg2),
        sample_rate=44100,
        fade_time=0.2,
        crossfade_time=1.5,
    )

    audio_small_chunks = _render_all(session, chunk_size=1000)
    audio_single_chunk = _render_all(session, chunk_size=1_000_000)

    assert audio_small_chunks.shape == (44100 * 4, 2)
    assert np.allclose(audio_small_chunks, audio_single_chunk, atol=1e-9)


def test_segment_boundary_is_phase_continuous() -> None:
    single = SessionConfig(
        segments=(SegmentConfig(duration=2.0, carrier_freq=216.0, beat_freq=8.0),),
        fade_time=0.0,
        crossfade_time=0.0,
    )
    split = SessionConfig(
        segments=(
            SegmentConfig(duration=1.0, carrier_freq=216.0, beat_freq=8.0),
            SegmentConfig(duration=1.0, carrier_freq=216.0, beat_freq=8.0),
        ),
        fade_time=0.0,
        crossfade_time=0.0,
    )

    assert np.allclose(
        _render_all(single, 44100), _render_all(split, 44100), atol=1e-12
    )


def test_binaural_frequencies_via_fft() -> None:
    seg = SegmentConfig(
        duration=1.0,
        carrier_freq=200.0,
        beat_freq=10.0,
        volume=0.5,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    audio = _render_all(session, chunk_size=44100)

    freqs = np.fft.rfftfreq(len(audio), 1.0 / session.sample_rate)
    left_peak = freqs[np.argmax(np.abs(np.fft.rfft(audio[:, 0])))]
    right_peak = freqs[np.argmax(np.abs(np.fft.rfft(audio[:, 1])))]

    assert left_peak == pytest.approx(195.0)
    assert right_peak == pytest.approx(205.0)


def test_high_binaural_frequencies_use_half_beat_offset() -> None:
    seg = SegmentConfig(
        duration=1.0,
        high_carrier_freq=400.0,
        high_beat_or_freq=20.0,
        high_mode="binaural",
        high_mix_volume=1.0,
        mod_depth=0.0,
        volume=0.5,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    audio = _render_all(session, chunk_size=44100)

    freqs = np.fft.rfftfreq(len(audio), 1.0 / session.sample_rate)
    left_peak = freqs[np.argmax(np.abs(np.fft.rfft(audio[:, 0])))]
    right_peak = freqs[np.argmax(np.abs(np.fft.rfft(audio[:, 1])))]

    assert left_peak == pytest.approx(390.0)
    assert right_peak == pytest.approx(410.0)


def test_edge_fades_and_amplitude_bounds() -> None:
    seg = SegmentConfig(duration=1.0, volume=0.8)
    session = SessionConfig(segments=(seg,), fade_time=0.1, crossfade_time=0.0)
    audio = _render_all(session, chunk_size=44100)

    assert np.all(np.abs(audio) <= 1.0)
    assert np.allclose(audio[0], 0.0)
    assert np.allclose(audio[-1], 0.0, atol=1e-6)


def test_wav_roundtrip_and_cli_smoke(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = SessionConfig(
        segments=(SegmentConfig(duration=0.5, volume=0.5),),
        fade_time=0.05,
        crossfade_time=0.0,
    )
    wav_file = write_wav(tmp_path / "out.wav", synthesize(session), session.sample_rate)
    loaded, sr = read_wav(wav_file)

    assert sr == session.sample_rate
    assert loaded.shape == (int(0.5 * sr), 2)

    monkeypatch.chdir(tmp_path)
    exit_code = main(["-p", "theta-gamma", "-d", "0.5", "-o", "cli_test.wav"])
    assert exit_code == 0
    assert (tmp_path / "output" / "cli_test.wav").exists()


def test_render_segment_window_matches_synth_and_splits_layers() -> None:
    seg_non_cfc = SegmentConfig(duration=1.0, beat_freq=10.0, volume=0.2)
    seg_cfc = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="iso",
        high_mix_volume=0.3,
        volume=0.2,
    )
    session = SessionConfig(
        segments=(seg_non_cfc, seg_cfc),
        fade_time=0.0,
        crossfade_time=0.5,
    )

    lo0, hi0 = render_segment_window(
        session, segment_index=0, segment_start=0, segment_end=4410
    )
    full = _render_all(session, chunk_size=44100)
    assert lo0.shape == (4410, 2)
    assert np.allclose(hi0, 0.0)
    assert np.allclose(lo0, full[:4410], atol=1e-12)

    lo1, hi1 = render_segment_window(
        session, segment_index=1, segment_start=1000, segment_end=5000
    )
    assert lo1.shape == (4000, 2)
    assert hi1.shape == (4000, 2)
    assert np.any(hi1 != 0.0)
    assert np.all(np.abs(lo1 + hi1) <= seg_cfc.volume + 1e-12)


def test_low_iso_mode_spectrum_and_mono_channels() -> None:
    seg = SegmentConfig(
        duration=1.0,
        carrier_freq=200.0,
        beat_freq=10.0,
        low_mode="iso",
        iso_depth=1.0,
        volume=0.5,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    audio = _render_all(session, chunk_size=44100)

    assert np.allclose(audio[:, 0], audio[:, 1])

    freqs = np.fft.rfftfreq(len(audio), 1.0 / session.sample_rate)
    mag = np.abs(np.fft.rfft(audio[:, 0]))
    carrier_bin = np.argmin(np.abs(freqs - 200.0))
    lower_sb_bin = np.argmin(np.abs(freqs - 190.0))
    upper_sb_bin = np.argmin(np.abs(freqs - 210.0))

    assert freqs[np.argmax(mag)] == pytest.approx(200.0)
    assert mag[lower_sb_bin] > mag[carrier_bin] * 0.4
    assert mag[upper_sb_bin] > mag[carrier_bin] * 0.4


def test_pink_noise_overlap_add_is_chunk_invariant() -> None:
    rng = np.random.default_rng(123)
    white = rng.standard_normal((10000, 2))

    gen_whole = PinkNoiseGenerator(44100, taps=1024, seed=42)
    out_whole = gen_whole.process_white(white)

    gen_chunked = PinkNoiseGenerator(44100, taps=1024, seed=42)
    out_chunked = np.concatenate(
        [gen_chunked.process_white(white[i : i + 700]) for i in range(0, 10000, 700)],
        axis=0,
    )

    assert np.allclose(out_whole, out_chunked, atol=1e-12)


def test_pink_noise_stereo_and_1f_spectrum() -> None:
    seg = SegmentConfig(
        duration=2.0,
        volume=0.0,
        pink_noise_volume=0.5,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    audio = np.concatenate(list(synthesize(session, seed=42)), axis=0)

    # Stereo channels should be uncorrelated
    corr = np.corrcoef(audio[:, 0], audio[:, 1])[0, 1]
    assert abs(corr) < 0.05

    # 1/f power spectrum: low-band power must clearly exceed high-band power
    freqs = np.fft.rfftfreq(len(audio), 1.0 / session.sample_rate)
    power = np.abs(np.fft.rfft(audio[:, 0])) ** 2
    low_band_power = np.mean(power[(freqs >= 100) & (freqs <= 400)])
    high_band_power = np.mean(power[(freqs >= 4000) & (freqs <= 8000)])
    assert low_band_power > high_band_power * 5.0
