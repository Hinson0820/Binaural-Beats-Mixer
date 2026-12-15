from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from binaural_beats_mixer import main as main_module
from binaural_beats_mixer.audio_io import read_audio, write_audio
from binaural_beats_mixer.main import main
from binaural_beats_mixer.models import SegmentConfig, SessionConfig
from binaural_beats_mixer.noise import PinkNoiseGenerator
from binaural_beats_mixer.synth import (
    render_segment_window,
    synthesize,
)


def _render_all(
    session: SessionConfig, chunk_size: int, seed: int | None = None
) -> np.ndarray:
    return np.concatenate(
        list(synthesize(session, chunk_size=chunk_size, seed=seed)), axis=0
    )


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
    wav_file = write_audio(
        tmp_path / "out.wav", synthesize(session), session.sample_rate
    )
    loaded, sr = read_audio(wav_file)

    assert sr == session.sample_rate
    assert loaded.shape == (int(0.5 * sr), 2)

    monkeypatch.chdir(tmp_path)
    exit_code = main(["-p", "theta-gamma", "-d", "0.5", "-o", "cli_test.wav"])
    assert exit_code == 0
    assert (tmp_path / "output" / "cli_test.wav").exists()


def test_flac_roundtrip_matches_wav_and_default_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = SessionConfig(
        segments=(SegmentConfig(duration=0.5, volume=0.5),),
        fade_time=0.05,
        crossfade_time=0.0,
    )
    # Same session rendered twice: deterministic (no pink noise -> no RNG)
    wav_file = write_audio(
        tmp_path / "out.wav", synthesize(session), session.sample_rate
    )
    flac_file = write_audio(
        tmp_path / "out.flac", synthesize(session), session.sample_rate
    )
    wav_data, sr = read_audio(wav_file)
    flac_data, flac_sr = read_audio(flac_file)

    assert flac_sr == sr
    assert flac_data.shape == wav_data.shape
    # Both paths quantize to 16-bit PCM via different scale factors
    # (x32767 truncated vs libsndfile x32768 rounded): stay within 1 LSB.
    assert np.allclose(flac_data, wav_data, atol=1.0 / 32767.0 + 1e-9)

    monkeypatch.chdir(tmp_path)
    exit_code = main(["-p", "theta-gamma", "-d", "0.5"])
    assert exit_code == 0
    assert (tmp_path / "output" / "binaural.flac").exists()


def test_write_audio_rejects_unknown_suffix(tmp_path: Path) -> None:
    session = SessionConfig(
        segments=(SegmentConfig(duration=0.5, volume=0.5),),
        fade_time=0.05,
        crossfade_time=0.0,
    )
    with pytest.raises(ValueError, match="Unsupported audio format"):
        write_audio(tmp_path / "out.mp3", synthesize(session), session.sample_rate)


def test_play_flag_plays_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    played: list[tuple[int, int]] = []

    def fake_play_chunks(chunks, sample_rate):
        played.append((sum(len(chunk) for chunk in chunks), sample_rate))

    monkeypatch.setattr(main_module, "play_chunks", fake_play_chunks)
    monkeypatch.chdir(tmp_path)
    exit_code = main(["-d", "0.5", "--play"])

    assert exit_code == 0
    assert played == [(int(0.5 * 44100), 44100)]
    assert not (tmp_path / "output").exists()


def test_play_flag_rejects_conflicting_options() -> None:
    with pytest.raises(SystemExit):
        main(["-d", "1", "--play", "--session-file", "whatever.yaml"])
    with pytest.raises(SystemExit):
        main(["-d", "1", "--play", "-o", "x.flac"])
    with pytest.raises(SystemExit):
        main(["-d", "1", "--play", "--visualize"])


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


def _low_high_band_ratio(noise: np.ndarray, sample_rate: int) -> float:
    freqs = np.fft.rfftfreq(len(noise), 1.0 / sample_rate)
    psd = np.abs(np.fft.rfft(noise[:, 0])) ** 2
    low = np.mean(psd[(freqs >= 50.0) & (freqs <= 200.0)])
    high = np.mean(psd[(freqs >= 4000.0) & (freqs <= 8000.0)])
    return low / high


def _color_change_session() -> SessionConfig:
    brown = SegmentConfig(
        duration=2.0, volume=0.0, pink_noise_volume=0.3, noise_exponent=2.0
    )
    white = SegmentConfig(
        duration=2.0, volume=0.0, pink_noise_volume=0.3, noise_exponent=0.0
    )
    return SessionConfig(
        segments=(brown, white), fade_time=0.0, crossfade_time=1.0
    )


def test_noise_color_blends_across_boundary() -> None:
    session = _color_change_session()
    sample_rate = session.sample_rate
    audio = np.concatenate(
        list(synthesize(session, chunk_size=44100, seed=7)), axis=0
    )

    # The crossfade window spans seconds 2-3; the spectrum morphs smoothly
    # from brown (1/f^2) to white (flat) instead of stepping at the boundary.
    early = _low_high_band_ratio(audio[int(2.05 * sample_rate):int(2.25 * sample_rate)], sample_rate)
    mid = _low_high_band_ratio(audio[int(2.45 * sample_rate):int(2.65 * sample_rate)], sample_rate)
    late = _low_high_band_ratio(audio[int(2.80 * sample_rate):int(2.95 * sample_rate)], sample_rate)

    assert early > 100.0  # still brown just after the boundary
    assert 3.0 < mid < 100.0  # halfway between the two colors
    assert late < 3.0  # essentially white before the window closes
    assert early > mid > late


def test_noise_color_blend_is_chunk_size_invariant() -> None:
    session = _color_change_session()
    merged = np.concatenate(
        list(synthesize(session, chunk_size=44100, seed=7)), axis=0
    )
    split = np.concatenate(
        list(synthesize(session, chunk_size=22050, seed=7)), axis=0
    )
    assert np.allclose(merged, split)


def test_vanishing_noise_keeps_its_color() -> None:
    brown = SegmentConfig(
        duration=2.0, volume=0.0, pink_noise_volume=0.3, noise_exponent=2.0
    )
    silent = SegmentConfig(duration=1.0, volume=0.0, pink_noise_volume=0.0)
    session = SessionConfig(
        segments=(brown, silent), fade_time=0.0, crossfade_time=1.0
    )
    sample_rate = session.sample_rate
    audio = np.concatenate(
        list(synthesize(session, chunk_size=44100, seed=7)), axis=0
    )

    # Mid-fade the dying noise must still be brown (the old kernel survives
    # the window); the old behavior re-colored it to the new segment's
    # default pink at the boundary while still audible.
    mid = _low_high_band_ratio(audio[int(2.20 * sample_rate):int(2.40 * sample_rate)], sample_rate)
    assert mid > 100.0

    # ...and the volume sweep still fades it to silence.
    early_rms = np.sqrt(np.mean(audio[int(2.00 * sample_rate):int(2.10 * sample_rate)] ** 2))
    late_rms = np.sqrt(np.mean(audio[int(2.85 * sample_rate):int(2.95 * sample_rate)] ** 2))
    assert late_rms < early_rms * 0.5


def test_noise_exponent_controls_spectrum_slope() -> None:
    sample_rate = 44100
    ratios = {
        exponent: _low_high_band_ratio(
            PinkNoiseGenerator(sample_rate, seed=12345, exponent=exponent).generate(
                sample_rate * 4
            ),
            sample_rate,
        )
        for exponent in (0.0, 1.0, 2.0)
    }

    assert 0.5 < ratios[0.0] < 2.0  # white: flat spectrum
    assert ratios[1.0] > ratios[0.0] * 10.0  # pink: 1/f
    assert ratios[2.0] > ratios[1.0] * 10.0  # brown: 1/f^2


def test_noise_exponent_steps_per_segment_and_is_chunk_invariant() -> None:
    seg_white = SegmentConfig(
        duration=1.0, volume=0.0, pink_noise_volume=0.8, noise_exponent=0.0
    )
    seg_brown = SegmentConfig(
        duration=1.0, volume=0.0, pink_noise_volume=0.8, noise_exponent=2.0
    )
    session = SessionConfig(
        segments=(seg_white, seg_brown), fade_time=0.0, crossfade_time=0.0
    )

    merged = np.concatenate(
        list(synthesize(session, chunk_size=44100, seed=2024)), axis=0
    )
    split = np.concatenate(
        list(synthesize(session, chunk_size=22050, seed=2024)), axis=0
    )
    assert np.allclose(merged, split)

    sample_rate = session.sample_rate
    white_ratio = _low_high_band_ratio(merged[:sample_rate], sample_rate)
    brown_ratio = _low_high_band_ratio(merged[sample_rate:], sample_rate)
    assert 0.5 < white_ratio < 2.0
    assert brown_ratio > 20.0


def _iso_sideband_magnitude(shape: str, freq: float) -> float:
    seg = SegmentConfig(
        duration=2.0,
        carrier_freq=200.0,
        beat_freq=8.0,
        low_mode="iso",
        iso_depth=1.0,
        volume=0.5,
        low_pulse_shape=shape,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    audio = _render_all(session, chunk_size=44100)
    freqs = np.fft.rfftfreq(len(audio), 1.0 / session.sample_rate)
    mag = np.abs(np.fft.rfft(audio[:, 0]))
    return np.max(mag[(freqs >= freq - 1.0) & (freqs <= freq + 1.0)])


def test_pulse_shapes_add_harmonics_to_iso_pulse() -> None:
    # sine: envelope oscillates only at the beat -> sidebands at carrier ± beat.
    # sharp (sine^3) adds 2x/3x beat harmonics; drum (decaying hits) adds all.
    sine_3x = _iso_sideband_magnitude("sine", 200.0 + 3 * 8.0)
    sharp_3x = _iso_sideband_magnitude("sharp", 200.0 + 3 * 8.0)
    sine_4x = _iso_sideband_magnitude("sine", 200.0 + 4 * 8.0)
    drum_4x = _iso_sideband_magnitude("drum", 200.0 + 4 * 8.0)

    assert sharp_3x > sine_3x * 20.0
    assert drum_4x > sine_4x * 20.0


def test_high_pulse_shape_adds_cfc_envelope_harmonics() -> None:
    def third_to_first_sideband_ratio(shape: str) -> float:
        seg = SegmentConfig(
            duration=2.0,
            beat_freq=6.0,
            high_beat_or_freq=40.0,
            high_mode="binaural",
            high_carrier_freq=800.0,
            high_mix_volume=1.0,
            mod_depth=1.0,
            volume=0.5,
            high_pulse_shape=shape,
        )
        session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
        audio = _render_all(session, chunk_size=44100)
        signal = audio[:, 0] + audio[:, 1]
        freqs = np.fft.rfftfreq(len(signal), 1.0 / session.sample_rate)
        mag = np.abs(np.fft.rfft(signal))
        # Upper sidebands of the 820 Hz tone: 1st at 800+20+6, 3rd at 800+20+18
        first = np.max(mag[(freqs >= 825.0) & (freqs <= 827.0)])
        third = np.max(mag[(freqs >= 837.0) & (freqs <= 839.0)])
        return third / first

    assert third_to_first_sideband_ratio("sharp") > (
        third_to_first_sideband_ratio("sine") * 10.0
    )


def _render_segment(**overrides: Any) -> np.ndarray:
    seg = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
        **overrides,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    return _render_all(session, chunk_size=44100)


def test_high_envelope_shape_defaults_to_pulse_shape() -> None:
    # Unset high_envelope_shape inherits high_pulse_shape, so rendering with
    # it unset must equal rendering with it set explicitly.
    inherited = _render_segment(
        high_mode="iso", high_pulse_shape="drum"
    )
    explicit = _render_segment(
        high_mode="iso", high_pulse_shape="drum", high_envelope_shape="drum"
    )
    assert np.allclose(inherited, explicit)


def test_envelope_shape_is_independent_of_pulse_shape() -> None:
    # Binaural high mode never renders the iso pulse, so with equal effective
    # envelope shapes the pulse shape cannot leak into the output...
    env_from_pulse = _render_segment(high_mode="binaural", high_pulse_shape="drum")
    env_explicit = _render_segment(
        high_mode="binaural", high_pulse_shape="sine", high_envelope_shape="drum"
    )
    assert np.allclose(env_from_pulse, env_explicit)

    # ...while in iso mode, changing only the envelope shape changes the CFC
    # modulation and therefore the render.
    env_sine = _render_segment(
        high_mode="iso", high_pulse_shape="drum", high_envelope_shape="sine"
    )
    env_drum = _render_segment(
        high_mode="iso", high_pulse_shape="drum", high_envelope_shape="drum"
    )
    assert not np.allclose(env_sine, env_drum)


def _band_peak(signal: np.ndarray, sample_rate: int, lo: float, hi: float) -> float:
    # Hann-windowed magnitude peak in a frequency band; the window suppresses
    # rectangular leakage from far-away tones so band comparisons stay clean.
    windowed = signal * np.hanning(len(signal))
    freqs = np.fft.rfftfreq(len(signal), 1.0 / sample_rate)
    mag = np.abs(np.fft.rfft(windowed))
    return float(np.max(mag[(freqs >= lo) & (freqs <= hi)]))


def test_low_layer_segue_fades_out_then_in() -> None:
    binaural = SegmentConfig(
        duration=1.0, carrier_freq=200.0, beat_freq=10.0, volume=0.5
    )
    iso = SegmentConfig(
        duration=1.0,
        carrier_freq=400.0,
        beat_freq=6.0,
        low_mode="iso",
        volume=0.5,
    )
    session = SessionConfig(
        segments=(binaural, iso), fade_time=0.0, crossfade_time=0.5
    )

    # Early in the window: the old binaural character (195/205 Hz), no 400 Hz
    lo_early, _ = render_segment_window(
        session, segment_index=1, segment_start=0, segment_end=5512
    )
    early = lo_early[:, 0] + lo_early[:, 1]
    old = _band_peak(early, session.sample_rate, 190.0, 210.0)
    new = _band_peak(early, session.sample_rate, 395.0, 405.0)
    assert old > new * 50.0

    # At the handover (window midpoint) both components are silent
    lo_mid, _ = render_segment_window(
        session, segment_index=1, segment_start=11020, segment_end=11030
    )
    assert np.all(np.abs(lo_mid) < 1e-6)

    # Late in the window: the new iso character (400 Hz), no old tones
    lo_late, _ = render_segment_window(
        session, segment_index=1, segment_start=11025, segment_end=16537
    )
    late = lo_late[:, 0] + lo_late[:, 1]
    old = _band_peak(late, session.sample_rate, 190.0, 210.0)
    new = _band_peak(late, session.sample_rate, 395.0, 405.0)
    assert new > old * 50.0


def test_high_layer_segue_keeps_own_character() -> None:
    cfc_binaural = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
    )
    cfc_iso = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="iso",
        high_carrier_freq=1200.0,
        high_mix_volume=0.5,
        volume=0.5,
    )
    session = SessionConfig(
        segments=(cfc_binaural, cfc_iso), fade_time=0.0, crossfade_time=0.5
    )

    # Early: the dying high layer is binaural at 780/820 Hz, not iso at 1200
    _, hi_early = render_segment_window(
        session, segment_index=1, segment_start=0, segment_end=5512
    )
    early = hi_early[:, 0] + hi_early[:, 1]
    old = _band_peak(early, session.sample_rate, 775.0, 825.0)
    new = _band_peak(early, session.sample_rate, 1190.0, 1210.0)
    assert old > new * 50.0

    # Late: the emerging high layer is iso at 1200 Hz, no old tones
    _, hi_late = render_segment_window(
        session, segment_index=1, segment_start=11025, segment_end=16537
    )
    late = hi_late[:, 0] + hi_late[:, 1]
    old = _band_peak(late, session.sample_rate, 775.0, 825.0)
    new = _band_peak(late, session.sample_rate, 1190.0, 1210.0)
    assert new > old * 50.0


def test_envelope_shape_change_segues_high_layer() -> None:
    # The envelope formula changed (sine -> drum) while the pulse shape stayed,
    # so the high layer must segue even though both sides are binaural.
    smooth = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
    )
    choppy = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
        high_envelope_shape="drum",
    )
    session = SessionConfig(
        segments=(smooth, choppy), fade_time=0.0, crossfade_time=0.5
    )

    # At the window midpoint (t = 1.25 s) both segue components are silent
    _, hi_mid = render_segment_window(
        session, segment_index=1, segment_start=11020, segment_end=11030
    )
    assert np.all(np.abs(hi_mid) < 1e-6)

    # ...and the segue output is chunk-size invariant.
    merged = _render_all(session, chunk_size=44100)
    split = _render_all(session, chunk_size=22050)
    assert np.allclose(merged, split)


def test_inert_shape_change_does_not_dip_the_layer() -> None:
    # Binaural rendering ignores pulse shapes, so a sine -> sharp change
    # between two binaural segments is inert: the layer must ride the
    # parameter sweep at full level instead of segue-dipping to silence.
    # Both checks compare the crossfade midpoint against the same window of an
    # equivalent single-segment render; render_segment_window starts with a
    # fresh phase state, so identical parameters yield identical waveforms and
    # a segue dip would break the equality loudly.
    first = SegmentConfig(
        duration=1.0,
        carrier_freq=200.0,
        beat_freq=10.0,
        volume=0.5,
        low_pulse_shape="sine",
    )
    second = SegmentConfig(
        duration=1.0,
        carrier_freq=200.0,
        beat_freq=10.0,
        volume=0.5,
        low_pulse_shape="sharp",
    )
    session = SessionConfig(
        segments=(first, second), fade_time=0.0, crossfade_time=0.5
    )
    steady_session = SessionConfig(
        segments=(first,), fade_time=0.0, crossfade_time=0.0
    )

    lo_mid, _ = render_segment_window(
        session, segment_index=1, segment_start=10584, segment_end=11466
    )
    lo_ref, _ = render_segment_window(
        steady_session, segment_index=0, segment_start=10584, segment_end=11466
    )
    assert np.allclose(lo_mid, lo_ref)

    # Same for the high layer: equal explicit envelope shapes, differing pulse
    # shapes, both binaural -> no segue dip.
    hfirst = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
        high_pulse_shape="sine",
        high_envelope_shape="drum",
    )
    hsecond = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
        high_pulse_shape="drum",
        high_envelope_shape="drum",
    )
    hsession = SessionConfig(
        segments=(hfirst, hsecond), fade_time=0.0, crossfade_time=0.5
    )
    hsteady_session = SessionConfig(
        segments=(hfirst,), fade_time=0.0, crossfade_time=0.0
    )

    _, hi_mid = render_segment_window(
        hsession, segment_index=1, segment_start=10584, segment_end=11466
    )
    _, hi_ref = render_segment_window(
        hsteady_session, segment_index=0, segment_start=10584, segment_end=11466
    )
    assert np.allclose(hi_mid, hi_ref)


def _burst_render(**overrides: Any) -> np.ndarray:
    # high_mix_volume=1.0 zeroes the low layer's mix, so the full-mix render
    # isolates the (gated) high layer.
    seg = SegmentConfig(
        duration=6.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=1.0,
        volume=0.5,
        **overrides,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    return _render_all(session, chunk_size=44100)


def _window_rms(audio: np.ndarray, sample_rate: int, lo: float, hi: float) -> float:
    return float(
        np.sqrt(np.mean(audio[int(lo * sample_rate):int(hi * sample_rate)] ** 2))
    )


def test_high_burst_gate_shapes() -> None:
    # P=2 s, D=1 s, F=0.25 s: bursts at [0, 1] and [2, 3]. Comparing against
    # an ungated render at the same absolute times cancels the CFC envelope,
    # so the RMS ratios track the gate directly.
    gated = _burst_render(
        high_burst_period=2.0, high_burst_duration=1.0, high_burst_fade=0.25
    )
    continuous = _burst_render()
    sr = 44100

    # Ramp midpoint (t = 0.125 s): gate = 0.5 -> amplitude ratio 0.5
    mid = _window_rms(gated, sr, 0.12, 0.13) / _window_rms(continuous, sr, 0.12, 0.13)
    assert 0.35 < mid < 0.65

    # Burst bodies: full level, on both the first and the second burst
    assert _window_rms(gated, sr, 0.4, 0.6) > _window_rms(continuous, sr, 0.4, 0.6) * 0.9
    assert _window_rms(gated, sr, 2.4, 2.6) > _window_rms(continuous, sr, 2.4, 2.6) * 0.9

    # Between bursts: silent
    assert _window_rms(gated, sr, 1.45, 1.55) < _window_rms(continuous, sr, 1.45, 1.55) * 0.05


def test_high_burst_truncates_to_segment_end() -> None:
    # P=0.9, D=0.8, F=0.05: bursts at [0, 0.8] and [0.9, 1.7), but the segment
    # is 1.0 s long, so the final burst is truncated to [0.9, 1.0] with its
    # fade-out landing exactly on the boundary instead of hard-cutting.
    seg = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=1.0,
        volume=0.5,
        high_burst_period=0.9,
        high_burst_duration=0.8,
        high_burst_fade=0.05,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    high = _render_all(session, chunk_size=44100)[:, 0] + _render_all(
        session, chunk_size=44100
    )[:, 1]
    sr = session.sample_rate

    # The schedule starts from silence: the first burst ramps in from 0.
    assert _window_rms(high, sr, 0.0, 0.004) < _window_rms(high, sr, 0.4, 0.5) * 0.2

    # The truncated burst still reaches full level mid-burst...
    assert _window_rms(high, sr, 0.93, 0.97) > 0.0
    # ...and the gate is 0 exactly at the segment boundary.
    assert _window_rms(high, sr, 0.998, 1.0) < _window_rms(high, sr, 0.93, 0.97) * 0.05


def test_high_burst_gating_is_chunk_size_invariant() -> None:
    seg = SegmentConfig(
        duration=6.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="iso",
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
        high_burst_period=2.0,
        high_burst_duration=1.0,
        high_burst_fade=0.25,
    )
    session = SessionConfig(segments=(seg,), fade_time=0.0, crossfade_time=0.0)
    merged = _render_all(session, chunk_size=44100)
    split = _render_all(session, chunk_size=1102)  # awkward size crossing burst edges
    assert np.allclose(merged, split)


def test_high_burst_hands_over_silently_across_segments() -> None:
    # Both segments are burst-gated and the high layer changes mode (segue):
    # the previous side ends at gate 0, the next schedule starts from silence,
    # so the high layer is silent around the boundary and ramps in after it.
    first = SegmentConfig(
        duration=2.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=1.0,
        volume=0.5,
        high_burst_period=2.0,
        high_burst_duration=1.0,
        high_burst_fade=0.25,
    )
    second = SegmentConfig(
        duration=2.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="iso",
        high_carrier_freq=1200.0,
        high_mix_volume=1.0,
        volume=0.5,
        high_burst_period=2.0,
        high_burst_duration=1.0,
        high_burst_fade=0.25,
    )
    session = SessionConfig(
        segments=(first, second), fade_time=0.0, crossfade_time=0.5
    )
    high = _render_all(session, chunk_size=44100)[:, 0] + _render_all(
        session, chunk_size=44100
    )[:, 1]
    sr = session.sample_rate

    # Boundary at t = 2.0 s: silent from both sides.
    assert _window_rms(high, sr, 1.95, 2.05) < _window_rms(high, sr, 0.4, 0.6) * 0.1

    # The second segment's first burst ramps in and reaches full level.
    assert _window_rms(high, sr, 2.4, 2.6) > 0.0

    # Chunk invariance through the segue + gating path.
    merged = _render_all(session, chunk_size=44100)
    split = _render_all(session, chunk_size=22050)
    assert np.allclose(merged, split)


def test_per_segment_crossfade_overrides_session() -> None:
    # B owns a 1.5 s crossfade while the session default is 0.5 s. With the
    # override the volume sweep is still in progress at 0.75 s into B; with
    # the fallback it finished long ago.
    first = SegmentConfig(duration=2.0, carrier_freq=200.0, beat_freq=6.0, volume=0.2)
    second_override = SegmentConfig(
        duration=2.0, carrier_freq=200.0, beat_freq=6.0, volume=0.8,
        crossfade_time=1.5,
    )
    second_fallback = SegmentConfig(
        duration=2.0, carrier_freq=200.0, beat_freq=6.0, volume=0.8
    )
    override_session = SessionConfig(
        segments=(first, second_override), fade_time=0.0, crossfade_time=0.5
    )
    fallback_session = SessionConfig(
        segments=(first, second_fallback), fade_time=0.0, crossfade_time=0.5
    )
    sr = override_session.sample_rate

    override = _render_all(override_session, chunk_size=44100)
    fallback = _render_all(fallback_session, chunk_size=44100)

    # Mid-sweep: the override is still ramping (quieter than the finished
    # fallback sweep).
    assert _window_rms(override, sr, 2.7, 2.8) < _window_rms(fallback, sr, 2.7, 2.8) * 0.9

    # After the override's window both renders are identical.
    assert np.allclose(override[int(3.5 * sr):], fallback[int(3.5 * sr):])

    # Chunk invariance through the per-segment window.
    assert np.allclose(override, _render_all(override_session, chunk_size=1102))


def test_crossfade_falls_back_to_session() -> None:
    # crossfade_time=None on a segment renders identically to spelling out the
    # session-level value explicitly.
    first = SegmentConfig(duration=2.0, carrier_freq=200.0, beat_freq=6.0, volume=0.2)
    implicit = SessionConfig(
        segments=(
            first,
            SegmentConfig(duration=2.0, carrier_freq=200.0, beat_freq=6.0, volume=0.8),
        ),
        fade_time=0.0,
        crossfade_time=0.5,
    )
    explicit = SessionConfig(
        segments=(
            first,
            SegmentConfig(
                duration=2.0, carrier_freq=200.0, beat_freq=6.0, volume=0.8,
                crossfade_time=0.5,
            ),
        ),
        fade_time=0.0,
        crossfade_time=0.5,
    )
    assert np.allclose(
        _render_all(implicit, chunk_size=44100), _render_all(explicit, chunk_size=44100)
    )


def test_crossfade_longer_than_segment_clamps() -> None:
    # A 5 s crossfade into a 1 s segment clamps to the segment length: the
    # render is bit-identical to declaring the 1 s crossfade explicitly. Both
    # segments carry noise (different colors, same seed) so the noise blend
    # window is exercised through the same clamp.
    first = SegmentConfig(
        duration=1.0, carrier_freq=200.0, beat_freq=6.0, volume=0.5,
        pink_noise_volume=0.3, noise_exponent=1.0,
    )

    def second(crossfade: float) -> SegmentConfig:
        return SegmentConfig(
            duration=1.0, carrier_freq=300.0, beat_freq=6.0, volume=0.5,
            pink_noise_volume=0.3, noise_exponent=2.0, crossfade_time=crossfade,
        )

    overhanging = SessionConfig(
        segments=(first, second(5.0)), fade_time=0.0, crossfade_time=0.5
    )
    exact = SessionConfig(
        segments=(first, second(1.0)), fade_time=0.0, crossfade_time=0.5
    )
    merged = _render_all(overhanging, chunk_size=44100, seed=42)
    assert np.allclose(merged, _render_all(exact, chunk_size=44100, seed=42))
    assert np.allclose(merged, _render_all(overhanging, chunk_size=1102, seed=42))
    assert np.all(np.isfinite(merged))


def test_segue_is_chunk_size_invariant() -> None:
    seg_binaural = SegmentConfig(
        duration=1.0,
        carrier_freq=200.0,
        beat_freq=10.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=0.4,
        volume=0.3,
    )
    seg_iso = SegmentConfig(
        duration=1.0,
        carrier_freq=400.0,
        beat_freq=6.0,
        low_mode="iso",
        high_beat_or_freq=40.0,
        high_mode="iso",
        high_carrier_freq=1200.0,
        high_mix_volume=0.4,
        volume=0.3,
    )
    session = SessionConfig(
        segments=(seg_binaural, seg_iso), fade_time=0.0, crossfade_time=0.5
    )

    merged = _render_all(session, chunk_size=44100)
    split = _render_all(session, chunk_size=22050)
    assert np.allclose(merged, split)


def test_volume_sweeps_across_segment_boundary() -> None:
    quiet = SegmentConfig(
        duration=0.5, carrier_freq=200.0, beat_freq=7.3, volume=0.05
    )
    loud = SegmentConfig(duration=0.5, carrier_freq=200.0, beat_freq=7.3, volume=0.5)
    session = SessionConfig(
        segments=(quiet, loud),
        fade_time=0.0,
        crossfade_time=0.25,
    )
    audio = _render_all(session, chunk_size=44100)

    # A 200 Hz tone at full volume changes by < 0.02 per sample; the old
    # unswept volume stepped by ~0.4 at the boundary (carrier/beat phases are
    # chosen so the waveform is far from zero there).
    step = np.abs(np.diff(audio[:, 0]))
    assert np.all(step < 0.05)


def test_high_layer_emerges_at_target_character() -> None:
    plain = SegmentConfig(duration=1.0, beat_freq=10.0, volume=0.5)
    cfc = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="iso",
        high_carrier_freq=800.0,
        volume=0.5,
    )
    session = SessionConfig(
        segments=(plain, cfc),
        fade_time=0.0,
        crossfade_time=0.5,
    )

    # Early in the crossfade window the high layer must already sit at its
    # target 800 Hz carrier, not glide in from the non-CFC segment's 432 Hz
    # default (the old ungated sweep placed the peak around 432-524 Hz here).
    _, hi = render_segment_window(
        session, segment_index=1, segment_start=0, segment_end=5512
    )
    signal = hi[:, 0] + hi[:, 1]
    freqs = np.fft.rfftfreq(len(signal), 1.0 / session.sample_rate)
    mag = np.abs(np.fft.rfft(signal))
    assert freqs[np.argmax(mag)] == pytest.approx(800.0, abs=10.0)


def test_high_layer_holds_character_while_fading_out() -> None:
    cfc = SegmentConfig(
        duration=1.0,
        beat_freq=6.0,
        high_beat_or_freq=40.0,
        high_mode="binaural",
        high_carrier_freq=800.0,
        high_mix_volume=0.5,
        volume=0.5,
    )
    plain = SegmentConfig(duration=1.0, beat_freq=10.0, volume=0.5)
    session = SessionConfig(
        segments=(cfc, plain),
        fade_time=0.0,
        crossfade_time=0.5,
    )

    # Late in the crossfade window the dying high layer must still sit at its
    # own character (binaural sidebands at 780/820); the old ungated sweep
    # dove toward the non-CFC segment's 432 Hz default while fading out.
    # Band energy rather than argmax: the half-beat sidebands land between
    # FFT bins in this short tapered window, so the peak smears.
    _, hi = render_segment_window(
        session, segment_index=1, segment_start=16537, segment_end=22050
    )
    signal = hi[:, 0] + hi[:, 1]
    freqs = np.fft.rfftfreq(len(signal), 1.0 / session.sample_rate)
    mag = np.abs(np.fft.rfft(signal))
    held_band = np.mean(mag[(freqs >= 750.0) & (freqs <= 850.0)] ** 2)
    glide_band = np.mean(mag[(freqs >= 400.0) & (freqs <= 550.0)] ** 2)
    assert held_band > glide_band * 10.0
