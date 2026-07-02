# Binaural Beats Mixer

Generate binaural beats and cross-frequency coupled (CFC) audio — stereo WAV
files for brainwave entrainment. Supports single segments via CLI flags,
multi-segment sessions with parameter crossfades, isochronic pulsing,
visualization, and session files with per-segment overrides. Only dependency:
`numpy`.

## Requirements

- Python 3.14+
- `numpy`
- `matplotlib` (optional — only needed for visualization and Oster curve plots)

## Quick start

```powershell
pip install numpy
python binaural_beats.py -p alpha -d 600 -o alpha_10min.wav
```

## Warnings

- **Delta and theta waves** cause drowsiness. Never listen while driving,
  operating machinery, or doing tasks requiring alertness.
- **Alpha waves** — do not drive or operate machinery while listening.
- **High beta** (20+ Hz) can increase anxiety in sensitive individuals —
  start with short sessions, keep volume low.
- **Always use headphones** — binaural beats require isolation between ears.
  Speakers collapse the stereo field and the effect is lost.
- **Barely audible is fine**. Louder does not mean stronger entrainment.
- If you have epilepsy, consult a doctor before using rhythmic audio stimulation.

## Usage

```
python binaural_beats.py [-h] [-p PRESET] [-c CARRIER] [-b BEAT] [-d DURATION]
                         [-o OUTPUT] [-v VOLUME] [-f FADE]
                         [--visualize]
```

### Basic options

| Option | Default | Description |
|--------|---------|-------------|
| `-p, --preset` | — | Preset name (overrides `--beat`/`--f-hi`) |
| `-c, --carrier` | 216 Hz | Center carrier frequency |
| `-b, --beat` | 10 Hz | Beat (difference) frequency |
| `-d, --duration` | 300 s | Output length |
| `-o, --output` | `binaural.wav` | Output filename (saved in `output/`) |
| `-v, --volume` | 0.01 | Amplitude (0–1) |
| `-f, --fade` | 0.5 s | Fade in/out length |
| `--visualize` | — | Generate waveform visualization (requires `matplotlib`) |

CFC, session, and visualization options are documented in their respective
sections below.

### Examples

```powershell
# 10-minute theta meditation track
python binaural_beats.py -p theta -d 600 -o meditate.wav

# Multi-segment session from a JSON file
python binaural_beats.py --session-file sessions/meditation.json -o session.wav

# Generate waveform visualization
python binaural_beats.py -p alpha -d 300 --visualize
```

## CFC mode

Cross-Frequency Coupling (CFC) adds a second tone whose volume pulses at the
beat rhythm — mimicking **phase-amplitude coupling (PAC)** found in the brain,
where a slow rhythm's phase controls the amplitude of a faster one.

When `--f-hi` is set, two layers are generated and summed:

1. **Low layer** — binaural beat at `beat` Hz on `carrier` Hz (L/R detuned).
   Entrains the slow rhythm.
2. **High layer** — tone at `hi_carrier` Hz, amplitude-modulated at `beat`
   Hz via `envelope = 1 + mod_depth × cos(2π × beat × t + phase_offset)`.

### CFC options

| Option | Default | Description |
|--------|---------|-------------|
| `--f-hi` | — | High frequency for CFC mode (Hz). Not set = no CFC. |
| `--hi-mode` | `binaural` | `iso` or `binaural` — how the high layer is presented |
| `--mod-depth` | 0.5 | Modulation depth 0–1 for the CFC envelope |
| `--hi-carrier` | 432 Hz | Carrier frequency for the high layer |
| `--hi-mix` | 0.2 | High layer mix ratio 0–1 (lower = quieter high) |
| `--iso-depth` | 0.9 | Isochronic pulse depth 0–1. 1 = fully mutes between pulses, 0 = no pulse |
| `--phase-offset` | 0° | High envelope phase offset (0–360). 0° = peak aligns with beat, 180° = trough aligns |

### High layer presentation

| Mode | What you get | Best for |
|------|-------------|----------|
| `binaural` | L/R detuned at `f_hi` Hz: `hi_carrier ± f_hi/2` | Second binaural beat at `f_hi` Hz (≤ 30 Hz) |
| `iso` | `hi_carrier` Hz tone pulsed at `f_hi` Hz, nested inside `beat`-Hz envelope | Gamma (40 Hz+) — see [Oster curve](#the-oster-curve) |

In `iso` mode, the high layer's formula is:

```
gamma_pulse = (1 - iso_depth) + iso_depth × 0.5 × (1 + sin(2π × f_hi × t))
theta_env   = 1 + mod_depth × cos(2π × beat × t + phase_offset)
high_layer  = hi_gain × theta_env × gamma_pulse × sin(2π × hi_carrier × t)
```

At `--iso-depth 1.0` (default), `gamma_pulse` ranges 0–1, fully muting the
carrier between pulses for a classic isochronic feel. At `--iso-depth 0.7`,
it ranges 0.3–1 — gentler pulse, no silence gap. At `--iso-depth 0`, the
pulse is disabled and the carrier plays constantly.

Both layers are normalized so `--volume` means the same peak level regardless
of CFC settings.

### CFC cautions

- **Start with low mod_depth** (0.2–0.4). High depth can sound warbling or unsettling.
- **`--hi-mode iso` is recommended for gamma** (40 Hz+) — the binaural beat
  at 400 Hz + 40 Hz is hard for the brain to detect.
- **Keep carriers separated** — `--carrier` (216) and `--hi-carrier` (432)
  are an octave apart, which prevents frequency masking.
- **Low beat + high mod_depth** (e.g., delta at 2 Hz with depth 0.8+) can
  pulse slowly enough to be distracting rather than relaxing.

### Harmonic relationship between beat and f_hi

In CFC mode, the high layer pulses at `f_hi` Hz inside a `beat`-Hz envelope.
When `beat` and `f_hi` are not integer multiples of each other, the pulse
lands at different phases of each successive beat cycle. For example, with
`beat=6`, `f_hi=40` (GCD=2), the full pattern repeats every 0.5 seconds
(3 beat cycles), and the high-layer amplitude varies from one cycle to the
next:

```
gamma pulse phase at consecutive beat peaks: sin(40π/3), sin(80π/3), sin(40π)
                                      ≈      0.87,         0,       -0.87
```

This creates a richer, evolving texture within each repeat — not a steady
pulse. It is an intentional audible feature, not a bug. If you prefer the
high layer to peak identically in every beat cycle, choose `f_hi` as a
multiple of `beat` (e.g., `beat=6`, `f_hi=36` instead of 40).

### Examples

```powershell
# Theta-gamma CFC with two binaural beats (alert meditation)
python binaural_beats.py --f-hi 40 -p theta -d 600 -o theta_gamma.wav

# Same, but with isochronic high tone instead of binaural
python binaural_beats.py --f-hi 40 --hi-mode iso -p theta -d 600 -o theta_gamma_iso.wav

# Subtle coupling for sleep
python binaural_beats.py --f-hi 40 --mod-depth 0.3 -p delta -d 1800

# Trough-aligned gamma (180° phase offset)
python binaural_beats.py --f-hi 40 --hi-mode iso --phase-offset 180 -p theta -d 600

# High layer only (pure isochronic gamma)
python binaural_beats.py --f-hi 40 --hi-mode iso --hi-mix 1 -p theta -d 600
```

## Session mode

Combine multiple segments into a single session file for progressive sessions —
e.g., start with alpha for focus, then theta-gamma for deep meditation, then
delta for rest. Segments transition via a smooth crossfade sweep.

### Session options

| Option | Default | Description |
|--------|---------|-------------|
| `--session-file` | — | JSON session file with segment definitions |
| `--crossfade` | 30 s | Sweep duration between segments |

### Session file format

A JSON array of segment objects. Only `duration` is required; all other fields
inherit from CLI defaults (no inter-segment inheritance).

```json
[
  {"beat": 10, "volume": 0.1,  "duration": 300, "desc": "alpha settle"},
  {"beat": 6,  "f_hi": 40, "hi_mode": "iso", "hi_mix": 0.2,
   "volume": 0.18, "duration": 600, "desc": "gamma-theta iso"},
  {"beat": 2,  "hi_mix": 0, "volume": 0.03,
    "duration": 300, "desc": "delta sleep"}
]
```

| Field | Falls back to | Description |
|-------|---------------|-------------|
| `duration` | (required) | Segment length in seconds |
| `beat` | `--beat` | Beat frequency (Hz) |
| `carrier` | `--carrier` | Carrier frequency (Hz) |
| `f_hi` | `--f-hi` | High frequency for CFC mode |
| `hi_mode` | `--hi-mode` | `"iso"` or `"binaural"` |
| `mod_depth` | `--mod-depth` | Modulation depth 0–1 |
| `hi_carrier` | `--hi-carrier` | High layer carrier (Hz) |
| `hi_mix` | `--hi-mix` | High layer mix ratio 0–1 |
| `volume` | `--volume` | Amplitude 0–1 |
| `iso_depth` | `--iso-depth` | Isochronic pulse depth 0–1 |
| `phase_offset` | `--phase-offset` | High layer envelope phase offset 0–360° |
| `desc` | (informational) | Description label |

Each segment is fully explicit: all missing fields resolve to the CLI defaults,
not the previous segment. To disable the high layer on a segment, set
`"hi_mix": 0` — this silences the high carrier entirely regardless of `f_hi`
or `hi_mode`. Setting `"f_hi": null` only disables the pulse/beat in the high
layer, but the carrier tone still plays.

### Visualization

Pass `--visualize` to generate a waveform plot per segment, saved alongside
the WAV as `<name>_viz.png`. Each plot shows 3 beat cycles of the combined
L+R signal with its envelope. CFC segments show low and high layers
separately (blue/red) with a combined trace (black):

![Session visualization](docs/session_viz.png)

Requires `matplotlib` (optional dependency).

### Crossfade

During the `--crossfade` period at the start of each segment, numeric
parameters (beat, carrier, f_hi, hi_carrier, etc.) sweep linearly from the
previous segment's values to the new segment's values. Categorical parameters
(`hi_mode`) and snapped parameters (`volume`, `iso_depth`) stay constant
within each segment.

Transitions between CFC and non-CFC segments: `f_hi` sweeps to or from 0,
and the gain normalizer adjusts automatically (when `hi_mix` = 0 the CFC
formula collapses to simple binaural).

### Examples

```powershell
# 20-minute progressive session
python binaural_beats.py --session-file sessions/meditation.json -o progressive.wav

# Faster transitions
python binaural_beats.py --session-file session.json --crossfade 5 -o quick.wav
```

## Presets

### Simple presets

| Preset | Beat | Primary band | Sub-band(s) | Use case |
|--------|------|-------------|-------------|----------|
| `delta` | 2 Hz | Delta | Low Delta | Deep sleep, rest |
| `theta` | 6 Hz | Theta | Low–High Theta | Meditation, creativity |
| `alpha` | 10 Hz | Alpha | Low–High Alpha | Relaxed focus, calm |
| `beta` | 20 Hz | Beta | Mid–High Beta | Concentration, study |
| `gamma` | 40 Hz | Gamma | Low–High Gamma | Peak cognition, insight |

### CFC presets

| Preset | Beat + f_hi | hi_mode | hi_mix | phase_offset | Effect | Caution |
|--------|-------------|---------|--------|-------------|--------|---------|
| `theta-gamma` | 6 + 40 Hz | iso | 0.1 | 180° | Lucid dreaming, hypnagogic awareness — theta dream-states with gamma self-awareness. The same coupling seen in REM sleep when frontal gamma spikes and the sleeper "wakes up" within the dream. | Best used right before sleep or during meditation. May induce sleep paralysis in the transition zone — start with short sessions. Not for driving. |
| `delta-gamma` | 2 + 40 Hz | iso | 0.1 | 180° | Conscious deep rest — awareness persisting through delta-level regeneration. Memory consolidation, *yoga nidra*-like state. The body is in deep sleep but a thread of awareness remains. | Strictly for sleep or deep rest sessions. Start with `--mod-depth 0.3` — slow pulsing can be distracting at high depth. Not for driving. |
| `alpha-gamma` | 10 + 40 Hz | iso | 0.5 | 0° | Flow state — alpha's relaxed spaciousness with gamma's cognitive binding. The 10 Hz rhythm is naturally pleasant, like a gentle shimmer. | Generally safe and comfortable. Best for creative work or light meditation. |
| `theta-beta` | 6 + 18 Hz | binaural | 0.5 | 0° | Attention regulation — theta's dreamy awareness coupled with beta's active focus. Balances inward reflection with outward alertness. | Not for sleep. Works well for reading, studying, or tasks that need sustained attention without hyper-focus. |

## The Oster curve

[Gerald Oster's 1973 research](https://www.binauralbeatsmeditation.com/oster-curve/)
mapped how clearly binaural beats are perceived across different carrier
frequencies. The curve peaks around **440–460 Hz** (strongest perception)
and falls off below ~100 Hz and above ~800 Hz. At 400 Hz the curve peaks
around **~26 Hz (high beta)** — for `f_hi` at gamma (40 Hz+), binaural beats
are past the peak and harder to perceive. Use `--hi-mode iso` so gamma
pulsing is physically present in the waveform, not reliant on the stereo
illusion.

Our defaults sit deliberately on the curve:
- **216 Hz** low carrier — near the theta/alpha sweet spot
- **432 Hz** high carrier — near the high beta peak

![Oster curve](docs/oster-curve.png)

Regenerate the plot with `python plot_oster.py` (requires `matplotlib`).

## Sub-bands reference

| Band | Sub-band | Range | Details | Caution |
|------|----------|-------|---------|---------|
| **Epsilon** | — | 0.1–0.5 Hz | Deepest sleep, unconsciousness, void-like state | Never while driving |
| **Delta** | Low Delta | 0.5–2.0 Hz | Physical regeneration, cellular clean-up, hormone release | Drowsiness — not for active tasks |
| | High Delta | 2.0–4.0 Hz | Transition to light sleep; present in brain injuries or severe learning fatigue | Drowsiness — not for active tasks |
| **Theta** | Low Theta | 4.0–5.5 Hz | Deep emotional processing, twilight dreaming, long-term memory access | Impaired focus |
| | High Theta | 5.5–8.0 Hz | Working memory, spatial navigation, creative flow states | Impaired focus |
| **Alpha** | Low Alpha | 8.0–10.0 Hz | Emotional calming, physical relaxation, internal idling | May cause drowsiness |
| | High Alpha | 10.0–12.0 Hz | Top-down selective attention, cognitive speed, peak performance | Caution when driving |
| **Beta** | Low Beta / SMR | 12.0–15.0 Hz | Relaxed focused attention, external processing without tension | Generally safe |
| | Mid Beta | 15.0–20.0 Hz | Active mental energy, analytic thinking, high alertness | May interfere with sleep |
| | High Beta | 20.0–30.0 Hz | Hyper-vigilance, stress rumination, fight-or-flight | Can trigger anxiety or panic |
| **Gamma** | Low Gamma | 30.0–45.0 Hz | Sensory binding — unified visual, auditory, tactile perception | Intense at high volume |
| | High Gamma | 45.0–100.0 Hz | Peak learning spikes, complex problem-solving, linguistic tasks | Intense at high volume |
| **Lambda** | — | ~200 Hz | Visual processing, saccade-related (not entrained) | Informational only |
