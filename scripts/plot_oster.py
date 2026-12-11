from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from binaural_beats_mixer.models import SegmentConfig

X_LIMIT = 1350.0
Y_LIMIT = 28.0

# Gamma (30+ Hz) sits above Y_LIMIT on the Oster curve
BRAINWAVE_BANDS = (
    ("Delta", 0.5, 4.0, "#4a90d9"),
    ("Theta", 4.0, 8.0, "#50c878"),
    ("Alpha", 8.0, 13.0, "#f5a623"),
    ("Beta", 13.0, 30.0, "#e67e22"),
)

# Keep inline if small, or load from data/oster_curve.json (see load_oster_data)
OSTER_CURVE_DATA: list[tuple[float, float]] = [
    # ... paste your (carrier_hz, max_beat_hz) pairs here ...
]


def load_oster_data(json_path: Path | None = None) -> tuple[np.ndarray, np.ndarray]:
    points = (
        json.loads(json_path.read_text(encoding="utf-8"))
        if json_path is not None
        else OSTER_CURVE_DATA
    )
    arr = np.asarray(points, dtype=np.float64)
    return arr[:, 0], arr[:, 1]


def plot_oster_curve(
    output_path: str | Path = Path("docs/oster-curve.png"),
    data_path: Path | None = None,
) -> Path:
    carriers, beats = load_oster_data(data_path)

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(carriers, beats, color="tab:blue", linewidth=2)
    ax.fill_between(carriers, beats, alpha=0.1, color="tab:blue")

    for label, y0, y1, color in BRAINWAVE_BANDS:
        y_top = min(y1, Y_LIMIT)
        if y_top <= y0:
            continue
        ax.axhspan(y0, y_top, alpha=0.07, color=color, zorder=0)
        ax.text(
            X_LIMIT - 5,
            (y0 + y_top) / 2,
            label,
            fontsize=8,
            color=color,
            va="center",
            ha="right",
            fontweight="bold",
        )

    defaults = SegmentConfig()
    annotations = (
        (defaults.carrier_freq, f"Low carrier\n({defaults.carrier_freq:g} Hz)", 40, 2),
        (
            defaults.high_carrier_freq,
            f"High carrier\n({defaults.high_carrier_freq:g} Hz)",
            -120,
            -3,
        ),
    )
    for x, label, dx, dy in annotations:
        y = float(np.interp(x, carriers, beats))
        ax.axvline(x, ymax=y / Y_LIMIT, linestyle="--", color="gray", linewidth=0.8)
        ax.plot(x, y, "o", color="tab:red", markersize=6)
        ax.annotate(
            label,
            xy=(x, y),
            xytext=(x + dx, y + dy),
            arrowprops={"arrowstyle": "->", "color": "gray", "linewidth": 0.8},
            fontsize=9,
            color="tab:red",
            fontweight="bold",
        )

    ax.set_xlabel("Carrier frequency (Hz)", fontsize=11)
    ax.set_ylabel("Optimal beat frequency (Hz)", fontsize=11)
    ax.set_title(
        "Oster curve — Binaural beat perception vs carrier frequency", fontsize=13
    )
    ax.set_xlim(0, X_LIMIT)
    ax.set_ylim(0, Y_LIMIT)
    ax.grid(True, alpha=0.3)

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def main() -> int:
    data_path = Path("data/oster_curve.json")
    saved_path = plot_oster_curve(data_path=data_path)
    print(f"Saved {saved_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
