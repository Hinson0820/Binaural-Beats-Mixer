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
  $$P_{\text{lo}}(t) = (1 - d_{\text{lo}}) + \frac{d_{\text{lo}}}{2}\bigl(1 + \sin 2\phi_b(t)\bigr)$$
  $$L_{\text{lo}}(t) = R_{\text{lo}}(t) = g_{\text{lo}}\thinspace P_{\text{lo}}(t)\sin\bigl(\phi_c(t)\bigr)$$

---

## 4. CFC Phase-Amplitude Envelope

Using the accumulated full-beat phase $2\phi_b(t)$ keeps the modulation locked to the slow rhythm across crossfades:

$$E(t) = 1 + d \cos\bigl(2\phi_b(t) + \theta_0\bigr), \qquad \theta_0 = \frac{\pi}{180}\thinspace\text{phase-offset}^\circ$$

At $\theta_0 = 0^\circ$, high-layer bursts peak alongside the low-layer beat peaks; at $\theta_0 = 180^\circ$, they peak in the beat troughs.

---

## 5. High Layer (`--high-mode`)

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

## 6. Pink Noise ($1/f$ Background)

Uncorrelated stereo white noise $w_L(t), w_R(t) \sim \mathcal{N}(0, 1)$ is filtered continuously across chunks using Overlap-Add FFT convolution with a Hann-windowed linear-phase FIR kernel $h$ ($4096$ taps):

$$|H(f)| \propto \frac{1}{\sqrt{\max(f, 20\text{ Hz})}}$$

normalized such that $\sqrt{\sum h[n]^2} = 0.25$ (keeping ~99.99% of sample peaks within $[-1, 1]$ at full scale). With $g_{\text{noise}}(t)$ = `--pink-noise`:

$$L_{\text{noise}}(t) = g_{\text{noise}}(t)\thinspace (w_L * h)(t), \qquad R_{\text{noise}}(t) = g_{\text{noise}}(t)\thinspace (w_R * h)(t)$$

---

## 7. Combined Output, Edge Fades & Quantization

All active layers are summed, shaped by the raised-cosine fade window $w(t)$ of length $T_{\text{fade}}$ (`--fade-time`, clamped to $T / 2$), clipped to $[-1, 1]$, and quantized to 16-bit stereo PCM:

$$w_{\text{in}}(t) = \tfrac{1}{2}\left(1 - \cos\frac{\pi t}{T_{\text{fade}}}\right), \qquad w_{\text{out}}(t) = \tfrac{1}{2}\left(1 + \cos\frac{\pi (t - (T - T_{\text{fade}}))}{T_{\text{fade}}}\right)$$

$$L(t) = \mathrm{clip}\Bigl(w(t)\bigl(L_{\text{lo}}(t) + L_{\text{hi}}(t) + L_{\text{noise}}(t)\bigr),\thinspace -1,\thinspace 1\Bigr)$$

$$R(t) = \mathrm{clip}\Bigl(w(t)\bigl(R_{\text{lo}}(t) + R_{\text{hi}}(t) + R_{\text{noise}}(t)\bigr),\thinspace -1,\thinspace 1\Bigr)$$

---

## 8. Harmonic Relationship Between `beat_freq` and `high_beat_or_freq`

When $f_{\text{hi}}$ is not an integer multiple of `beat_freq`, the high pulse lands at different phases of successive beat cycles. For example, with `beat_freq=6` and `high_beat_or_freq=40` ($\gcd=2$), the full pattern repeats every $0.5\text{ s}$ ($3$ beat cycles):

```text
gamma pulse phase at consecutive beat peaks: sin(40π/3), sin(80π/3), sin(40π)
                                           ≈      0.87,         0,    -0.87
```

This creates an evolving texture rather than a rigid pulse. For identical high-layer peaks on every beat cycle, pick an integer multiple of `beat_freq` (such as the `theta-gamma-sync` preset with `beat_freq=6`, `high_beat_or_freq=36`).
