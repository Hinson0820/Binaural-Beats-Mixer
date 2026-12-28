# Binaural Beats Mixer

Generate binaural beats and cross-frequency coupled (CFC) audio — stereo WAV
files for brainwave entrainment. Supports single segments via CLI flags,
multi-segment sessions with smooth parameter sweeps, isochronic pulsing on both
low and high layers, optional stereo pink noise, and waveform visualization.

## Requirements & Quick Start

- **Python 3.14+**
- Managed with [`uv`](https://docs.astral.sh/uv/)
- **`numpy`** (required)
- Optional extras: **`viz`** (matplotlib) for `--visualize` and `plot_oster.py`, **`play`** (sounddevice) for `--play`

```sh
uv sync
uv run python -m binaural_beats_mixer -p alpha -d 600 -o alpha_10min.wav
```

To enable the optional extras, sync with what you need:

```sh
uv sync --extra viz --extra play   # or: uv sync --all-extras
```

## Safety & Listening Guidelines

- **Use headphones for binaural beats** — binaural mode relies on ear-to-ear isolation; speakers collapse the stereo field. If listening on speakers, use `--low-mode iso` (and `--high-mode iso` if CFC is enabled).
- **Barely audible is enough** — louder volume does not improve entrainment.
- **Do not drive or operate machinery** while listening to delta, theta, or alpha sessions.
- **High beta (20+ Hz)** can increase anxiety in sensitive listeners — start short and keep volume low.
- **Epilepsy caution** — consult a doctor before using rhythmic audio stimulation.

---

## Usage & Options

```text
uv run python -m binaural_beats_mixer [-h] [-p PRESET] [-c CARRIER_FREQ] [-b BEAT_FREQ]
                          [--low-mode {binaural,iso}] [-d DURATION] [-o OUTPUT]
                          [-v VOLUME] [-f FADE_TIME]
                          [--high-beat-freq HIGH_FREQ | --high-freq HIGH_FREQ]
                          [--high-mode {binaural,iso}] [--mod-depth MOD_DEPTH]
                          [--high-carrier-freq HZ] [--high-mix-volume RATIO]
                          [--iso-depth ISO_DEPTH] [--low-iso-depth DEPTH]
                          [--high-iso-depth DEPTH] [--phase-offset DEG]
                          [--pink-noise LEVEL] [--session-file PATH]
                          [--low-pulse-shape {sine,sharp,drum}]
                          [--high-pulse-shape {sine,sharp,drum}]
                          [--crossfade SEC] [--visualize]
```

### General & Output Options

| Option | Default | Description |
| -------- | --------- | ------------- |
| `-p, --preset` | — | Preset name (overrides `--beat-freq` and preset CFC settings) |
| `-o, --output` | `<session-stem>.flac` / `binaural.flac` | Output filename (saved under `output/`; `.wav` or `.flac` extension picks the format) |
| `-d, --duration` | `300` s | Duration for single-segment mode |
| `-v, --volume` | `0.01` | Peak output amplitude for tone layers (`0`–`1`) |
| `-f, --fade-time` | `0.5` s | Raised-cosine fade-in / fade-out duration |
| `--pink-noise` | `0.0` | Background stereo noise level (`0`–`1`; `0` = disabled; color via `--noise-exponent`) |
| `--noise-exponent` | `1` (pink) | Noise spectral exponent `0`–`3` (`0`=white, `1`=pink, `2`=brown — names accepted; per segment in session files) |
| `--visualize` | `false` | Save `<name>_viz.png` waveform plot (requires the `viz` extra) |
| `--play` | `false` | Audition: play the result instead of writing a file (single-segment mode only; requires the `play` extra) |

### Synthesis & CFC Options

| Option | Default | Description |
| -------- | --------- | ------------- |
| `-c, --carrier-freq` | `216` Hz | Low-layer center carrier frequency |
| `-b, --beat-freq` | `10` Hz | Low-layer beat / pulse frequency |
| `--low-mode` | `binaural` | Low-layer presentation: `binaural` or `iso` |
| `--high-beat-freq`, `--high-freq` | — | High-layer beat / pulse frequency for CFC mode (unset = no CFC) |
| `--high-mode` | `binaural` | High-layer presentation: `binaural` or `iso` |
| `--high-carrier-freq` | `432` Hz | High-layer carrier frequency |
| `--high-mix-volume` | `0.2` | High-layer mix ratio (`0`–`1`; lower = quieter high layer) |
| `--mod-depth` | `0.5` | Amplitude modulation depth (`0`–`1`) of the CFC envelope |
| `--iso-depth` | `0.9` | Shared isochronic pulse depth (`0`–`1`; `1` = full mute between pulses, `0` = steady) |
| `--low-iso-depth` | `None` | Override `iso_depth` for the low layer (`0`–`1`) |
| `--high-iso-depth` | `None` | Override `iso_depth` for the high layer (`0`–`1`) |
| `--phase-offset` | `0`° | Envelope phase offset (`0`–`360`); `0`° = peak aligned with beat, `180`° = trough aligned |
| `--low-pulse-shape` | `sine` | Isochronic pulse shape for the low layer: `sine`, `sharp` (sine³), `drum` (decaying hits) |
| `--high-pulse-shape` | `sine` | Isochronic pulse shape for the high layer (same options; also sets the CFC envelope shape unless `--high-envelope-shape` is given) |
| `--high-envelope-shape` | — | Shape of the high layer's CFC envelope (same options; defaults to `--high-pulse-shape`) |
| `--high-burst-period` | off | Gate the high layer into periodic bursts: seconds between burst starts (unset = continuous high layer) |
| `--high-burst-duration` | `10` s | Audible burst length when burst gating is on |
| `--high-burst-fade` | `1` s | Raised-cosine fade at each burst edge |

### Session Options

| Option | Default | Description |
| -------- | --------- | ------------- |
| `--session-file` | — | Path to YAML (or legacy JSON) session file defining multiple segments |
| `--crossfade` | `30` s | Default transition duration at the start of each subsequent segment (any segment may override with its own `crossfade_time`): parameters sweep linearly, or a changed layer segues (see [transition rules](docs/usage.md#segment-transitions)) |

Session files are YAML. A bare list of segments still works (legacy JSON
format); the full form adds a `defaults` block for values shared by all
segments, plus session-level `fade_time` / `crossfade_time`. Precedence:
per-segment values > CLI flags > `defaults` block > built-in defaults; a
segment's `crossfade_time` additionally falls back to the session-level value
(and is clamped to the segment's length). See
[Usage Reference](docs/usage.md#session-files) for the full field list and
transition rules.

```yaml
# sessions/meditation.yaml
fade_time: 1.0
crossfade_time: 20
defaults:
  volume: 0.05
  carrier_freq: 200
segments:
  - desc: wind down
    duration: 300
    beat_freq: 10
  - preset: theta-gamma
    duration: 600
    low_mode: iso
    low_iso_depth: 0.4
    low_pulse_shape: sharp
  - desc: deep sleep
    duration: 900
    beat_freq: 3
    crossfade_time: 15  # longer fade into this segment only
```

With a session file, the output defaults to `output/<session-stem>.flac`
(e.g. `output/meditation.flac`) unless `-o` is given.

---

## Presets

### Simple Presets

| Preset | Beat | Primary band | Sub-band | Use case |
| -------- | ------ | -------------- | ---------- | ---------- |
| `delta` | 2 Hz | Delta | Low Delta | Deep sleep, physical rest |
| `deep-theta` | 4.5 Hz | Theta | Low Theta | Twilight dreaming, deep emotional processing |
| `theta` | 6 Hz | Theta | High Theta | Meditation, creativity |
| `schumann` | 7.83 Hz | Theta–Alpha | — | Grounding, Schumann resonance border |
| `alpha` | 10 Hz | Alpha | Low–High Alpha | Relaxed focus, calm |
| `smr` | 14 Hz | Beta | Low Beta / SMR | Calm alert attention without anxiety |
| `beta` | 20 Hz | Beta | Mid–High Beta | Concentration, study |
| `gamma` | 40 Hz | Gamma | Low Gamma | Peak cognition, insight |

### CFC Presets

| Preset | Beat + High | `high_mode` | `high_mix_volume` | `phase_offset` | Effect | Caution |
| -------- | ------------- | ------------- | ------------------- | ---------------- | -------- | --------- |
| `delta-theta` | 2 + 6 Hz | `binaural` | `0.3` | `0`° | Deep restorative meditation and hypnagogic descent (3:1 coupling). | Drowsiness — rest/sleep only. |
| `delta-alpha` | 2 + 10 Hz | `binaural` | `0.3` | `0`° | Gentle sleep transition or relaxed daydreaming (5:1 coupling). | Not for driving. |
| `delta-gamma` | 2 + 40 Hz | `iso` | `0.1` | `180`° | Conscious deep rest / *yoga nidra*-like state with awareness persisting through delta regeneration. | Sleep/rest only; try `--mod-depth 0.3` if slow pulsing feels distracting. |
| `theta-beta` | 6 + 18 Hz | `binaural` | `0.5` | `0`° | Attention regulation — dreamy theta paired with active beta focus. | Not for sleep; suited to reading or sustained study. |
| `theta-gamma` | 6 + 40 Hz | `iso` | `0.1` | `180`° | Lucid dreaming / hypnagogic awareness (REM-like theta dream state with frontal gamma awareness). | Best before sleep or during meditation; may induce sleep paralysis in transition. |
| `theta-gamma-sync` | 6 + 36 Hz | `iso` | `0.15` | `180`° | Integer 6:1 harmonic variant of `theta-gamma` with identical high peaks on every beat cycle. | Same as `theta-gamma`. |
| `alpha-gamma` | 10 + 40 Hz | `iso` | `0.5` | `0`° | Flow state — relaxed alpha spaciousness paired with gamma cognitive binding. | Generally comfortable; good for creative work or light meditation. |
| `smr-gamma` | 14 + 42 Hz | `iso` | `0.3` | `0`° | Calm hyper-focus — 3:1 harmonic SMR coupled with gamma binding for studying or coding. | Avoid close to bedtime. |

---

## Examples

```sh
# 10-minute theta meditation
uv run python -m binaural_beats_mixer -p theta -d 600 -o meditate.wav

# Quick audition of flag tweaks (plays through speakers, writes nothing)
uv run python -m binaural_beats_mixer -p theta --low-mode iso --iso-depth 0.5 -d 15 --play

# Theta-gamma CFC with isochronic high pulses and trough alignment
uv run python -m binaural_beats_mixer -p theta -d 600 --high-freq 40 --high-mode iso --phase-offset 180

# Speaker-friendly dual isochronic theta-gamma with subtle pink noise
uv run python -m binaural_beats_mixer -p theta-gamma --low-mode iso --low-iso-depth 0.4 --pink-noise 0.02 -d 600

# Percussive isochronic pulses (fast attack, exponential decay)
uv run python -m binaural_beats_mixer -p theta --low-mode iso --low-pulse-shape drum -d 600

# Subtle sleep coupling
uv run python -m binaural_beats_mixer -p delta -d 1800 --high-freq 40 --mod-depth 0.3

# Pure high-layer isochronic gamma
uv run python -m binaural_beats_mixer -p theta -d 600 --high-freq 40 --high-mode iso --high-mix-volume 1

# Multi-segment session with waveform plot (writes output/meditation.flac)
uv run python -m binaural_beats_mixer --session-file sessions/meditation.yaml --visualize
```

### Save tone metadata alongside a recording

To compare the frequencies of simple presets without rendering audio, use
the optional [SSTIM](https://w3id.org/sstim) exporter. It uses the mixer's
`SegmentConfig.resolve` to apply the same preset defaults and overrides.

```sh
uv run --with sstim==0.5.1 python scripts/export_sstim.py alpha.ttl -p alpha -d 600 --base https://example.org/stimuli/alpha/
uv run --with sstim==0.5.1 python scripts/export_sstim.py pulses.ttl -p theta -c 200 --low-mode iso --base https://example.org/stimuli/pulses/
```

The first file links the left (211 Hz) and right (221 Hz) tones to one
10 Hz binaural beat. The second describes a 6 Hz amplitude modulation on
a 200 Hz carrier. Use a unique base URL you control for each stimulus.
The script downloads the pinned validation rules on first use and checks
the metadata before creating a new Turtle file.

This covers a single binaural or sinusoidally pulsed layer. CFC presets
are rejected. Keep the original mixer settings for fades, levels, pulse
depth and any other rendering details. The file describes the configured
frequencies and duration, without claiming a measured playback level.

---

## Documentation

- **[Usage Reference](docs/usage.md)** — session file format (all fields, legacy format), segment transition rules (sweeps, segues, noise color crossfade), volume & mixing guide, practical CFC tips, waveform visualization, and background (Oster curve, brainwave sub-bands)
- **[Mathematical Formulation](docs/math.md)** — the exact synthesis equations
