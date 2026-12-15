# Usage Reference

Deep reference for session files, segment transitions, mixing, and background
theory. For a quick start and the CLI option tables, see the
[README](../README.md); for the exact synthesis equations, see the
[Mathematical Formulation](math.md).

---

## Session Files

Session files are YAML (JSON also works — YAML is a superset). Two forms are
accepted:

**Full form** — a mapping with session-level settings and a `segments` list:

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
```

**Legacy form** — a bare list of segment mappings (segments only, no
`defaults` / `fade_time` / `crossfade_time`):

```json
[
  {"preset": "alpha", "duration": 300, "volume": 0.1, "desc": "alpha settle"},
  {"preset": "theta-gamma", "duration": 600, "high_mix_volume": 0.2,
   "volume": 0.18, "pink_noise_volume": 0.02, "desc": "gamma-theta iso"},
  {"preset": "delta", "duration": 300, "volume": 0.03, "pink_noise_volume": 0.02}
]
```

### Top-Level Keys

| Key | Default | Description |
| -------- | --------- | ------------- |
| `segments` | *(required)* | List of segment mappings (below) |
| `defaults` | — | Segment field values shared by all segments (same keys as a segment) |
| `fade_time` | `0.5` s | Raised-cosine fade-in/out at the start and end of the whole session |
| `crossfade_time` | `30` s | Default transition duration at the start of each subsequent segment (any segment may override with its own `crossfade_time`) |

Unknown top-level keys are rejected. The `--fade-time` / `--crossfade` CLI
flags override the file's `fade_time` / `crossfade_time`.

### Segment Fields

Each segment requires `duration`; every other field is optional. A segment may
also specify a `preset` shortcut, whose values are applied before the
segment's own fields.

| Field | CLI flag | Default | Description |
| -------- | --------- | --------- | ------------- |
| `duration` | `-d` | *(required)* | Segment length in seconds |
| `crossfade_time` | — | `null` | Crossfade duration at the start of **this** segment (transition from the previous one); `null` = session-level `crossfade_time`. Clamped to the segment length |
| `desc` | — | — | Free-text label (defaults to the preset name when a preset is given) |
| `carrier_freq` | `-c` | `216` | Low-layer center carrier frequency (Hz) |
| `beat_freq` | `-b` | `10` | Low-layer beat / pulse frequency (Hz) |
| `low_mode` | `--low-mode` | `binaural` | Low-layer presentation: `binaural` or `iso` |
| `volume` | `-v` | `0.01` | Peak output amplitude for tone layers (`0`–`1`) |
| `high_beat_or_freq` | `--high-beat-freq` / `--high-freq` | `null` | High-layer beat (binaural) or pulse rate (iso) in Hz; `null`/`0` disables the high layer |
| `high_mode` | `--high-mode` | `binaural` | High-layer presentation: `binaural` or `iso` |
| `high_carrier_freq` | `--high-carrier-freq` | `432` | High-layer carrier frequency (Hz) |
| `high_mix_volume` | `--high-mix-volume` | `0.2` | High-layer mix ratio (`0`–`1`; lower = quieter high layer) |
| `mod_depth` | `--mod-depth` | `0.5` | CFC amplitude-modulation depth (`0`–`1`) |
| `iso_depth` | `--iso-depth` | `0.9` | Shared isochronic pulse depth (`0`–`1`; `1` = full mute between pulses, `0` = steady) |
| `low_iso_depth` | `--low-iso-depth` | `null` | Overrides `iso_depth` for the low layer |
| `high_iso_depth` | `--high-iso-depth` | `null` | Overrides `iso_depth` for the high layer |
| `phase_offset` | `--phase-offset` | `0`° | CFC envelope phase offset (`0`–`360`); `0`° = peak aligned with beat, `180`° = trough aligned |
| `pink_noise_volume` | `--pink-noise` | `0.0` | Background stereo noise level (`0`–`1`; `0` = disabled) |
| `noise_exponent` | `--noise-exponent` | `1` (pink) | Noise spectral exponent `0`–`3`, or a name: `white` (`0`), `pink` (`1`), `brown`/`red` (`2`) |
| `low_pulse_shape` | `--low-pulse-shape` | `sine` | Low-layer isochronic pulse shape: `sine`, `sharp` (sine³), `drum` (decaying hits) |
| `high_pulse_shape` | `--high-pulse-shape` | `sine` | High-layer isochronic pulse shape (same options); also sets the CFC envelope shape unless `high_envelope_shape` is set |
| `high_envelope_shape` | `--high-envelope-shape` | `null` | Shape of the high layer's CFC envelope (same options); `null` inherits `high_pulse_shape` |
| `high_burst_period` | `--high-burst-period` | `null` | Gate the high layer into periodic bursts: seconds between burst starts; `null` = off (continuous high layer) |
| `high_burst_duration` | `--high-burst-duration` | `10` | Audible burst length in seconds when burst gating is on |
| `high_burst_fade` | `--high-burst-fade` | `1` | Raised-cosine fade at each burst edge, in seconds |

A segment without a high layer (`high_beat_or_freq` unset, `null`, or `0`)
renders no high layer at all — `high_mix_volume` only takes effect when CFC is
active.

### Value Resolution

Values are resolved per segment; missing fields **never** inherit from the
previous segment. Priority, highest first:

1. Per-segment values (including each segment's own `preset`, if any)
2. CLI flags
3. The `defaults` block
4. Built-in defaults

One field has an extra fallback tier: a segment's `crossfade_time`, when
unset everywhere above, defers to the session-level `crossfade_time` (CLI
`--crossfade` > file top-level value > `30` s builtin). Note this means
`defaults: {crossfade_time: ...}` takes precedence over the session-level
value.

With a session file, the output defaults to `output/<session-stem>.flac`
(e.g. `output/meditation.flac`) unless `-o` is given.

---

## Segment Transitions

At the start of segment *i* > 0, a crossfade window blends the previous
segment into the current one. Each segment owns its own crossfade: the window
length is that segment's `crossfade_time`, falling back to the session-level
`crossfade_time` when unset, and clamped to the segment's own length (a
crossfade that overhangs just spans the whole segment, so the previous side
always finishes fading out inside it — boundaries stay click-free). What
happens inside the window depends on what changes:

### Parameter Sweeps

Continuous parameters sweep linearly from segment *i−1* to segment *i*:

- **Always:** `carrier_freq`, `beat_freq`, `volume`, `high_mix_volume`, `pink_noise_volume`
- **Between two CFC segments only:** `high_beat_or_freq`, `high_carrier_freq`, `mod_depth`, `phase_offset` — when either side lacks the high layer, the audible side holds its own values while its mix volume fades in or out
- **Iso pulse depths** (`iso_depth` / `low_iso_depth` / `high_iso_depth`): sweep only while that layer pulses (`iso`) on the previous side; otherwise the current value holds (a binaural side's depth is inert)

### Segues (Formula Changes)

If a layer's synthesis formula changes across the boundary, parameter sweeps
cannot smooth the transition, so that layer **segues**: the previous rendering
fades out over the window's first half (holding its own parameters), the new
rendering fades in over the second half (holding the new ones), and both are
silent at the handover. Layers that keep the same formula always take the
sweep path.

Triggers are mode-aware — a shape change only counts as a formula change when
the shape is actually rendered (iso); binaural rendering ignores pulse shapes,
so an inert shape change does not dip the layer:

- **Low layer** segues when `low_mode` differs, or when both sides are `iso`
  and `low_pulse_shape` differs
- **High layer** (previous segment CFC) segues when `high_mode` differs, when
  the effective CFC envelope shape differs (`high_envelope_shape`, falling
  back to `high_pulse_shape`), or when both sides are `iso` and
  `high_pulse_shape` differs

### Noise Color Crossfade

The noise color (`noise_exponent`) never sweeps as a number — the two colors
crossfade instead:

- **Both sides audible:** the same white noise is filtered by both spectral
  kernels and blended with a raised-cosine weight — a smooth spectral morph
  with constant loudness
- **Vanishing side** (previous side audible, new side silent): the dying noise
  keeps its own color while the volume sweep fades it out
- **Appearing side** (previous side silent): the new color starts instantly,
  which is inaudible

### Edge Fades

`fade_time` applies a raised-cosine fade-in at the very start of the session
and fade-out at the very end, independent of segment crossfades.

### High-Layer Burst Gating

Setting `high_burst_period` gates the high layer into periodic bursts: it
plays for `high_burst_duration` seconds every `high_burst_period` seconds and
is silent in between, with raised-cosine fades (`high_burst_fade`) at each
edge — the same window shape as the segue fades. Everything else about the
high layer is unchanged inside a burst (CFC envelope, iso pulses, loudness),
and gating works with both `binaural` and `iso` presentation. It applies only
to the CFC high layer; segments without CFC are unaffected.

Each segment runs its own schedule starting from silence: the first burst
fades in at the segment start, and a burst that cannot finish before the
segment ends is faded out to land exactly on the boundary — so burst gating
never clicks at segment changes, and the gated layer hands over to the next
segment's schedule from silence. Burst settings snap per segment (they are
schedule parameters, not waveform parameters). Validation requires
`high_burst_duration + 2 * high_burst_fade <= high_burst_period`.

---

## Volume & Mixing Guide

- **Overall `volume`**: Keep it low (`0.01`–`0.1`) and adjust your system/headphone volume instead. The default `0.01` (−40 dBFS) is intentionally conservative for hearing safety; louder tones do not improve entrainment.
- **`pink_noise_volume` is an absolute level (`0`–`1`)**, not scaled by `volume`. Because the CFC high layer shares a fraction of `volume` (e.g., `0.2`) and is pulsed, setting the noise too high relative to `volume` will mask the high layer:
  - **No CFC** (low layer only): start with noise at **20%–40% of `volume`** (e.g. `0.002`–`0.004` at `volume 0.01`).
  - **Standard CFC** (`high_mix_volume 0.2`–`0.5`): start with **10%–20% of `volume`** (e.g. `0.001`–`0.002` at `volume 0.01`, or `0.01`–`0.02` at `volume 0.1`).
  - **Subtle CFC presets** (`theta-gamma` / `delta-gamma` with `high_mix_volume = 0.1`): keep the noise around **5%–10% of `volume`** (e.g. `0.0005`–`0.001` at `volume 0.01`), or raise `high_mix_volume` to `0.2`–`0.3`.

## Practical CFC Tips

- **Start with low `mod_depth` (`0.2`–`0.4`)** — high depth can sound warbling, especially on slow delta beats (`2` Hz).
- **Use `high-mode iso` for gamma (`40+` Hz)** — binaural beats above ~30 Hz fall past the Oster curve peak and are hard to perceive.
- **Keep carriers separated** — defaults `216` Hz and `432` Hz are an octave apart to avoid frequency masking.

---

## Waveform Visualization

Passing `--visualize` (requires the `viz` extra) saves `<name>_viz.png`
alongside the audio file, plotting 3 beat cycles around the steady center of
each segment (combined `L+R` with envelope, plus separate low/high traces in
blue/red for CFC segments):

![Session visualization](session_viz.png)

---

## Cross-Frequency Coupling (CFC)

CFC adds a faster rhythm (the **high layer**) whose amplitude is modulated at
the slow **beat** rhythm — mimicking **phase-amplitude coupling (PAC)** in the
brain, where a slow oscillation gates the amplitude of a faster one.

For the full synthesis equations — including gain normalization, `binaural` /
`iso` low & high layers, phase-continuous envelopes, pink noise $1/f$
filtering, edge fades, and harmonic ratios — see the
[Mathematical Formulation](math.md).

---

## Background & Reference

### The Oster Curve

[Gerald Oster's 1973 research](https://www.binauralbeatsmeditation.com/oster-curve/)
mapped how clearly binaural beats are perceived across carrier frequencies.
Perception peaks around **440–460 Hz** and drops off below ~100 Hz and above
~800 Hz. At 400 Hz, maximum detectable beat frequency peaks near **~26 Hz
(high beta)** — so gamma (`40+` Hz) uses `high-mode iso` to embed the pulse
directly in the waveform rather than relying on stereo illusion.

Default carriers sit intentionally on the curve:

- **216 Hz** (low) — near the theta/alpha sweet spot
- **432 Hz** (high) — near the high-beta peak and one octave above `216` Hz

![Oster curve](oster-curve.png)

Regenerate with `uv run python plot_oster.py` (requires the `viz` extra).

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
