# Binaural Beats Mixer

Generate binaural beats and cross-frequency coupled (CFC) audio — stereo WAV
files for brainwave entrainment. Supports single segments via CLI flags,
multi-segment sessions with smooth parameter sweeps, isochronic pulsing on both
low and high layers, optional stereo pink noise, and waveform visualization.

## Requirements & Quick Start

- **Python 3.14+**
- Managed with [`uv`](https://docs.astral.sh/uv/)
- **`numpy`** (required)
- **`matplotlib`** (optional — only needed for `--visualize` and `plot_oster.py`)

```sh
uv sync
uv run python -m binaural_beats_mixer -p alpha -d 600 -o alpha_10min.wav
```

If `matplotlib` is configured as an optional dependency, sync with:

```sh
uv sync --all-extras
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
                          [--crossfade SEC] [--visualize]
```

### General & Output Options

| Option | Default | Description |
| -------- | --------- | ------------- |
| `-p, --preset` | — | Preset name (overrides `--beat-freq` and preset CFC settings) |
| `-o, --output` | `binaural.wav` | Output filename (saved under `output/`) |
| `-d, --duration` | `300` s | Duration for single-segment mode |
| `-v, --volume` | `0.01` | Peak output amplitude for tone layers (`0`–`1`) |
| `-f, --fade-time` | `0.5` s | Raised-cosine fade-in / fade-out duration |
| `--pink-noise` | `0.0` | Background $1/f$ stereo pink noise level (`0`–`1`; `0` = disabled) |
| `--visualize` | `false` | Save `<name>_viz.png` waveform plot (requires `matplotlib`) |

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

### Session Options

| Option | Default | Description |
| -------- | --------- | ------------- |
| `--session-file` | — | Path to JSON session file defining multiple segments |
| `--crossfade` | `30` s | Linear parameter sweep duration at the start of each subsequent segment |

### Examples

```sh
# 10-minute theta meditation
uv run python -m binaural_beats_mixer -p theta -d 600 -o meditate.wav

# Theta-gamma CFC with isochronic high pulses and trough alignment
uv run python -m binaural_beats_mixer -p theta -d 600 --high-freq 40 --high-mode iso --phase-offset 180

# Speaker-friendly dual isochronic theta-gamma with subtle pink noise
uv run python -m binaural_beats_mixer -p theta-gamma --low-mode iso --low-iso-depth 0.4 --pink-noise 0.02 -d 600

# Subtle sleep coupling
uv run python -m binaural_beats_mixer -p delta -d 1800 --high-freq 40 --mod-depth 0.3

# Pure high-layer isochronic gamma
uv run python -m binaural_beats_mixer -p theta -d 600 --high-freq 40 --high-mode iso --high-mix-volume 1

# Multi-segment session with waveform plot
uv run python -m binaural_beats_mixer --session-file sessions/meditation.json -o session.wav --visualize
```

### Volume & Mixing Guide

- **Overall `--volume`**: Keep `--volume` low (`0.01`–`0.1`) and adjust your system/headphone volume instead. The default `0.01` (-40 dBFS) is intentionally conservative for hearing safety; louder tones do not improve entrainment.
- **`--pink-noise` is an absolute level (`0`–`1`)**, not scaled by `--volume`. Because the CFC high layer shares a fraction of `--volume` (e.g., `0.2`) and is pulsed, setting `--pink-noise` too high relative to `--volume` will mask the high layer:
  - **No CFC** (low layer only): start with `--pink-noise` at **20%–40% of `--volume`** (e.g. `0.002`–`0.004` at `--volume 0.01`).
  - **Standard CFC** (`--high-mix-volume 0.2–0.5`): start with **10%–20% of `--volume`** (e.g. `0.001`–`0.002` at `--volume 0.01`, or `0.01`–`0.02` at `--volume 0.1`).
  - **Subtle CFC presets** (`theta-gamma` / `delta-gamma` with `high_mix_volume = 0.1`): keep `--pink-noise` around **5%–10% of `--volume`** (e.g. `0.0005`–`0.001` at `--volume 0.01`), or raise `--high-mix-volume` to `0.2`–`0.3`.

### Practical CFC Tips

- **Start with low `--mod-depth` (`0.2`–`0.4`)** — high depth can sound warbling, especially on slow delta beats (`2` Hz).
- **Use `--high-mode iso` for gamma (`40+` Hz)** — binaural beats above ~30 Hz fall past the Oster curve peak and are hard to perceive.
- **Keep carriers separated** — defaults `216` Hz and `432` Hz are an octave apart to avoid frequency masking.

---

## Presets

### Simple Presets

| Preset | Beat | Primary band | Sub-band | Use case |
| -------- | ------ | -------------- | ---------- | ---------- |
| `epsilon` | 0.5 Hz | Epsilon | — | Deepest sleep, void-like rest |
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

## Session Mode & Visualization

### Session File Format

A JSON array of segment objects using `SegmentConfig` field names (`duration`, `carrier_freq`, `beat_freq`, `low_mode`, `volume`, `high_beat_or_freq`, `high_mode`, `high_carrier_freq`, `high_mix_volume`, `mod_depth`, `iso_depth`, `low_iso_depth`, `high_iso_depth`, `phase_offset`, `pink_noise_volume`, `desc`), plus an optional `"preset"` shortcut. Only `duration` is required.

```json
[
  {"preset": "alpha", "duration": 300, "volume": 0.1, "desc": "alpha settle"},
  {"preset": "theta-gamma", "duration": 600, "high_mix_volume": 0.2,
   "volume": 0.18, "pink_noise_volume": 0.02, "desc": "gamma-theta iso"},
  {"preset": "delta", "duration": 300, "volume": 0.03, "pink_noise_volume": 0.02}
]
```

**Resolution & crossfade rules:**

- Resolution priority per segment: CLI defaults < `preset` (if specified) < explicit segment fields. Missing fields never inherit from the previous segment.
- Segments without `high_beat_or_freq` (or with `null` / `0`, or `high_mix_volume: 0`) silence the high layer.
- During the `--crossfade` window at the start of segment $i > 0$, continuous parameters (`carrier_freq`, `beat_freq`, `high_beat_or_freq`, `high_carrier_freq`, `mod_depth`, `high_mix_volume`, `phase_offset`, `pink_noise_volume`) sweep linearly from segment $i-1$ to segment $i$.
- `low_mode`, `high_mode`, `volume`, `iso_depth`, `low_iso_depth`, and `high_iso_depth` snap per segment.

### Waveform Visualization

Passing `--visualize` saves `<name>_viz.png` alongside the WAV, plotting 3 beat cycles around the steady center of each segment (combined `L+R` with envelope, plus separate low/high traces in blue/red for CFC segments):

![Session visualization](docs/session_viz.png)

---

## Cross-Frequency Coupling (CFC)

CFC adds a faster rhythm (the **high layer**) whose amplitude is modulated at the slow **beat** rhythm — mimicking **phase-amplitude coupling (PAC)** in the brain, where a slow oscillation gates the amplitude of a faster one.

For full synthesis equations — including gain normalization, `binaural` / `iso` low & high layers, phase-continuous envelopes, pink noise $1/f$ filtering, edge fades, and harmonic ratios — see **[Mathematical Formulation](docs/math.md)**.

---

## Background & Reference

### The Oster Curve

[Gerald Oster's 1973 research](https://www.binauralbeatsmeditation.com/oster-curve/) mapped how clearly binaural beats are perceived across carrier frequencies. Perception peaks around **440–460 Hz** and drops off below ~100 Hz and above ~800 Hz. At 400 Hz, maximum detectable beat frequency peaks near **~26 Hz (high beta)** — so gamma (`40+` Hz) uses `--high-mode iso` to embed the pulse directly in the waveform rather than relying on stereo illusion.

Default carriers sit intentionally on the curve:

- **216 Hz** (low) — near the theta/alpha sweet spot
- **432 Hz** (high) — near the high-beta peak and one octave above `216` Hz

![Oster curve](docs/oster-curve.png)

Regenerate with `uv run python plot_oster.py` (requires `matplotlib`).

### Brainwave Sub-Bands

| Band | Sub-band | Range | Details | Caution |
| ------ | ---------- | ------- | --------- | --------- |
| **Epsilon** | — | 0.1–0.5 Hz | Deepest sleep, void-like state | Never while driving |
| **Delta** | Low Delta | 0.5–2.0 Hz | Physical regeneration, cellular clean-up, hormone release | Drowsiness |
| | High Delta | 2.0–4.0 Hz | Transition to light sleep | Drowsiness |
| **Theta** | Low Theta | 4.0–5.5 Hz | Deep emotional processing, twilight dreaming, long-term memory | Impaired focus |
| | High Theta | 5.5–8.0 Hz | Working memory, spatial navigation, creative flow | Impaired focus |
| **Alpha** | Low Alpha | 8.0–10.0 Hz | Emotional calming, physical relaxation, internal idling | May cause drowsiness |
| | High Alpha | 10.0–12.0 Hz | Selective attention, cognitive speed, peak performance | Caution when driving |
| **Beta** | Low Beta / SMR | 12.0–15.0 Hz | Relaxed focused attention without tension | Generally safe |
| | Mid Beta | 15.0–20.0 Hz | Active mental energy, analytic thinking, alertness | May interfere with sleep |
| | High Beta | 20.0–30.0 Hz | Hyper-vigilance, stress rumination, fight-or-flight | Can trigger anxiety |
| **Gamma** | Low Gamma | 30.0–45.0 Hz | Sensory binding — unified visual, auditory, tactile perception | Intense at high volume |
| | High Gamma | 45.0–100.0 Hz | Peak learning spikes, complex problem-solving | Intense at high volume |
| **Lambda** | — | ~200 Hz | Visual processing, saccade-related (not entrained) | Informational only |
