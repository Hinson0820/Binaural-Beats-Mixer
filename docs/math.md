# Synthesis & CFC Mathematical Formulation

This document describes the exact signal-processing equations used by `binaural_beats_mixer`.

---

## 1. Gain Normalization

Let $A \in [0, 1]$ be `--volume`, $m \in [0, 1]$ be the effective high-layer mix (`--high-mix-volume`, automatically $0$ when CFC is disabled), and $d \in [0, 1]$ be `--mod-depth`.

Both tone layers are normalized so their combined peak amplitude never exceeds $A$ regardless of CFC settings:

$$\text{norm} = \frac{1}{(1 - m) + m(1 + d)} = \frac{1}{1 + m \cdot d}$$

$$g_{\text{lo}} = A(1 - m)\cdot\text{norm}, \qquad g_{\text{hi}} = A\thinspace m\cdot\text{norm}$$

When $m = 0$, $g_{\text{lo}} = A$ and $g_{\text{hi}} = 0$, collapsing cleanly to the low layer alone.

---

## 2. Continuous Phase Integration

For instantaneous carrier frequency $f_c(t)$ (`carrier_freq`) and beat frequency $f_b(t)$ (`beat_freq`), phases are integrated continuously across chunks and segments to prevent clicks during parameter sweeps:

$$\phi_c(t) = 2\pi \int_0^t f_c(\tau)\thinspace d\tau, \qquad \phi_b(t) = 2\pi \int_0^t \frac{f_b(\tau)}{2}\thinspace d\tau$$

In discrete time at sample rate $f_s$, $\phi_b$ tracks the half-beat phase so that both `binaural` ($\phi_b$) and full-beat waveforms ($2\phi_b$) remain phase-locked even if `low_mode` switches across segments.

---

## 3. Low Layer (`--low-mode`)

Let $d_{\text{lo}}$ be `low_iso_depth` if set, otherwise `iso_depth`.

- **`binaural` mode** (headphones required):
  $$L_{\text{lo}}(t) = g_{\text{lo}} \sin\bigl(\phi_c(t) - \phi_b(t)\bigr), \qquad R_{\text{lo}}(t) = g_{\text{lo}} \sin\bigl(\phi_c(t) + \phi_b(t)\bigr)$$
  For constant frequencies, left and right channels differ by exactly $f_b$ Hz.

- **`iso` mode** (isochronic pulse; speaker-friendly):
  $$P_{\text{lo}}(t) = (1 - d_{\text{lo}}) + d_{\text{lo}}\thinspace s\bigl(2\phi_b(t)\bigr)$$
  $$L_{\text{lo}}(t) = R_{\text{lo}}(t) = g_{\text{lo}}\thinspace P_{\text{lo}}(t)\sin\bigl(\phi_c(t)\bigr)$$

  where $s$ is the pulse shape (`low_pulse_shape`, §5). The default `sine` shape $s(x) = \tfrac{1}{2}(1 + \sin x)$ reproduces the original $(1 - d_{\text{lo}}) + \tfrac{d_{\text{lo}}}{2}(1 + \sin 2\phi_b)$ exactly.

---

## 4. CFC Phase-Amplitude Envelope

Using the accumulated full-beat phase $2\phi_b(t)$ keeps the modulation locked to the slow rhythm across crossfades:

$$E(t) = 1 + d\Bigl(2\thinspace s\bigl(2\phi_b(t) + \theta_0 + \tfrac{\pi}{2}\bigr) - 1\Bigr), \qquad \theta_0 = \frac{\pi}{180}\thinspace\text{phase-offset}^\circ$$

where $s$ is the envelope shape (`high_envelope_shape`, falling back to `high_pulse_shape` when unset; §5); for the default `sine` shape the identity $2\,s(x + \tfrac{\pi}{2}) - 1 = \cos x$ reduces this to $E(t) = 1 + d\cos\bigl(2\phi_b(t) + \theta_0\bigr)$.

At $\theta_0 = 0^\circ$, high-layer bursts peak alongside the low-layer beat peaks; at $\theta_0 = 180^\circ$, they peak in the beat troughs.

---

## 5. Pulse Shapes (`low_pulse_shape` / `high_pulse_shape`)

A pulse shape maps unbounded phase (radians) to a dimensionless envelope in $[0, 1]$, peaking at $1$. It shapes the isochronic pulse (§3, §6) and replaces the bare cosine of the CFC envelope (§4); binaural rendering is pure tones and ignores it. The CFC envelope's shape is selectable independently (`high_envelope_shape`) and defaults to the high layer's pulse shape.

| name | $s(x)$ | character |
| -------- | -------- | ----------- |
| `sine` (default) | $\tfrac{1}{2}(1 + \sin x)$ | smooth sinusoidal pulse |
| `sharp` | $\bigl[\tfrac{1}{2}(1 + \sin x)\bigr]^3$ | narrower pulses; adds harmonics at $2\times$ and $3\times$ the pulse rate |
| `drum` | $e^{-6\,\mathrm{wrap}(x)}$, $\mathrm{wrap}(x) = (x \bmod 2\pi)/2\pi \in [0, 1)$ | fast-attack hits decaying to $\approx 0.25\%$ by the wrap; percussive texture |

---

## 6. High Layer (`--high-mode`)

Let $\phi_{hc}(t) = 2\pi \int_0^t f_{hc}(\tau)\thinspace d\tau$ be the high-layer carrier phase (`high_carrier_freq`), $f_{\text{hi}}(t)$ be `high_beat_or_freq` (`--high-beat-freq` / `--high-freq`), and $d_{\text{hi}}$ be `high_iso_depth` if set, otherwise `iso_depth`.

- **`binaural` mode** (best for $f_{\text{hi}} \le 30\text{ Hz}$):
  $$\phi_{hb}(t) = 2\pi \int_0^t \frac{f_{\text{hi}}(\tau)}{2}\thinspace d\tau$$
  $$L_{\text{hi}}(t) = g_{\text{hi}}\thinspace E(t)\sin\bigl(\phi_{hc}(t) - \phi_{hb}(t)\bigr), \qquad R_{\text{hi}}(t) = g_{\text{hi}}\thinspace E(t)\sin\bigl(\phi_{hc}(t) + \phi_{hb}(t)\bigr)$$

- **`iso` mode** (recommended for gamma $40\text{ Hz+}$):
  $$\phi_{hp}(t) = 2\pi \int_0^t f_{\text{hi}}(\tau)\thinspace d\tau$$
  $$P_{\text{hi}}(t) = (1 - d_{\text{hi}}) + \frac{d_{\text{hi}}}{2}\bigl(1 + \sin\phi_{hp}(t)\bigr)$$
  $$L_{\text{hi}}(t) = R_{\text{hi}}(t) = g_{\text{hi}}\thinspace E(t)\thinspace P_{\text{hi}}(t)\sin\bigl(\phi_{hc}(t)\bigr)$$

  At `iso_depth = 0.9` (default), $P(t) \in [0.1, 1.0]$; at `1.0`, it fully mutes between pulses; at `0.0`, pulsing is disabled.

---

## 7. Background Noise ($1/f^p$, `--noise-exponent`)

Uncorrelated stereo white noise $w_L(t), w_R(t) \sim \mathcal{N}(0, 1)$ is filtered continuously across chunks using Overlap-Add FFT convolution with a Hann-windowed linear-phase FIR kernel $h$ ($4096$ taps). The spectral exponent $p$ = `--noise-exponent` (per segment; $0$ = white, $1$ = pink, $2$ = brown) shapes the kernel as

$$|H(f)| \propto \frac{1}{\max(f, 20\text{ Hz})^{p/2}}$$

so the power spectral density is $\propto 1/f^{p}$. The color never sweeps as a number; at a segment boundary where it changes, the previous color's kernel stays alive and the shared white stream is filtered by both kernels, whose outputs blend with a raised-cosine weight

$$w_{\text{old}}(u) = \tfrac{1}{2}\bigl(1 + \cos \pi u\bigr), \qquad w_{\text{new}} = 1 - w_{\text{old}}$$

($u$ = position in the crossfade window). The kernels are linear-phase with identical delay, so the blend is exactly an interpolation of the magnitude response — a smooth spectral morph with no loudness dip. If the new side is silent, the swap is deferred so the fading noise keeps its own color to silence; if the previous side is silent, the swap is instant (inaudible). Weights are position-based, so the blend is bit-identical across chunk sizes.

normalized such that $\sqrt{\sum h[n]^2} = 0.25$ (keeping ~99.99% of sample peaks within $[-1, 1]$ at full scale). With $g_{\text{noise}}(t)$ = `--pink-noise`:

$$L_{\text{noise}}(t) = g_{\text{noise}}(t)\thinspace (w_L * h)(t), \qquad R_{\text{noise}}(t) = g_{\text{noise}}(t)\thinspace (w_R * h)(t)$$

---

## 8. Combined Output, Edge Fades & Quantization

All active layers are summed, shaped by the raised-cosine fade window $w(t)$ of length $T_{\text{fade}}$ (`--fade-time`, clamped to $T / 2$), clipped to $[-1, 1]$, and quantized to 16-bit stereo PCM:

$$w_{\text{in}}(t) = \tfrac{1}{2}\left(1 - \cos\frac{\pi t}{T_{\text{fade}}}\right), \qquad w_{\text{out}}(t) = \tfrac{1}{2}\left(1 + \cos\frac{\pi (t - (T - T_{\text{fade}}))}{T_{\text{fade}}}\right)$$

$$L(t) = \mathrm{clip}\Bigl(w(t)\bigl(L_{\text{lo}}(t) + L_{\text{hi}}(t) + L_{\text{noise}}(t)\bigr),\thinspace -1,\thinspace 1\Bigr)$$

$$R(t) = \mathrm{clip}\Bigl(w(t)\bigl(R_{\text{lo}}(t) + R_{\text{hi}}(t) + R_{\text{noise}}(t)\bigr),\thinspace -1,\thinspace 1\Bigr)$$

### Segment transitions (crossfade window)

At the start of segment $i > 0$, a crossfade window opens. Its length is that segment's own `crossfade_time`, falling back to the session-level value when unset, and clamped to the segment's length in samples:

$$T_x = \min\bigl(\mathrm{crossfade}(i) \cdot f_s,\; L_i\bigr) \text{ samples}$$

With normalized position $u = t / T_x \in [0, 1)$:

- **Compatible layers** (same mode and rendered shapes): a single rendering chain runs and continuous parameters sweep linearly from segment $i-1$ to $i$ across the window.
- **Formula change**: parameter sweeps cannot smooth a formula change, so that layer **segues**. The previous component renders with its own held parameters, the new component with the new ones, both driven by a shared piecewise clock $f(t) = f_{i-1}$ for $u < \tfrac{1}{2}$ and $f_i$ for $u \ge \tfrac{1}{2}$, and weighted by raised-cosine half-windows:

  A mode switch (`binaural` ↔ `iso`) always segues the layer. A shape change segues only when the shape is actually rendered: pulse shapes are inert in `binaural` mode, so the low layer segues on a `low_pulse_shape` change only between two `iso` segments, and the high layer (previous segment CFC) segues on a `high_pulse_shape` change only between two `iso` segments — plus whenever the effective CFC envelope shape (`high_envelope_shape`, falling back to `high_pulse_shape`) differs. An inert shape change between two `binaural` segments sweeps through with no dip.

$$w_{\text{out}}(u) = \tfrac{1}{2}\Bigl(1 + \cos\bigl(\pi \min(2u, 1)\bigr)\Bigr), \qquad w_{\text{in}}(u) = \tfrac{1}{2}\Bigl(1 - \cos\bigl(\pi \max(2u - 1, 0)\bigr)\Bigr)$$

The dying side spans $u \in [0, \tfrac{1}{2})$ and the emerging side $u \in [\tfrac{1}{2}, 1)$; both are exactly zero at the handover, so the transition is click-free by construction. The clamp guarantees this for any configured crossfade: $T_x \le L_i$ puts the dying side's fade-out ($u = \tfrac{1}{2}$) strictly inside the segment, so a previous side that is still sounding can never be hard-cut at the boundary. Because clocks and weights depend only on position $u$, segue output is bit-identical across chunk sizes. High-layer beat clocks follow each side's own mode scale during a high-layer segue (binaural reads the half-beat clock, iso pulses at the full rate). Known approximation: during a high-layer segue the dying CFC envelope reads the shared transitioning low-layer beat clock rather than holding its own. Background noise (§7) crossfades its color across the same window when both sides are audible, keeps the old color while fading out, and switches instantly when the other side is silent.

### Burst gating (high layer)

With `high_burst_period` $P$ set, the high-layer gain is additionally multiplied by a periodic gate. For burst duration $D$ and fade $F$ (with $D + 2F \le P$), writing $u = t - kP$ for the position inside the current period ($k = \lfloor t/P \rfloor$):

$$g(t) = \min\Bigl(\tfrac{1}{2}\bigl(1 - \cos\tfrac{\pi u}{F}\bigr),\; \tfrac{1}{2}\bigl(1 - \cos\tfrac{\pi (D - u)}{F}\bigr)\Bigr)$$

The $\min$ of a raised-cosine ramp-in and ramp-out is 1 in the burst body, gives the familiar half-window shape at both edges (reducing to a square gate when $F = 0$), and is exactly 0 outside $[0, D)$. Chunks entirely between bursts are skipped, so the high clocks freeze there just as they do when the layer is silent. Each segment runs its own schedule from silence, and the final burst of a segment is truncated ($D$ shortened to the remaining time) so the gate reaches exactly 0 at the segment boundary — burst gating never clicks at segment changes, and the gated layer hands over to the next segment's schedule from silence. The gate depends only on sample position, so gated output is bit-identical across chunk sizes.

---

## 9. Harmonic Relationship Between `beat_freq` and `high_beat_or_freq`

When $f_{\text{hi}}$ is not an integer multiple of `beat_freq`, the high pulse lands at different phases of successive beat cycles. For example, with `beat_freq=6` and `high_beat_or_freq=40` ($\gcd=2$), the full pattern repeats every $0.5\text{ s}$ ($3$ beat cycles):

```text
gamma pulse phase at consecutive beat peaks: sin(40π/3), sin(80π/3), sin(40π)
                                           ≈      0.87,         0,    -0.87
```

This creates an evolving texture rather than a rigid pulse. For identical high-layer peaks on every beat cycle, pick an integer multiple of `beat_freq` (such as the `theta-gamma-sync` preset with `beat_freq=6`, `high_beat_or_freq=36`).
