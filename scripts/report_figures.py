"""Generate measured figures used by the course report and code guide."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import wfdb
from matplotlib.patches import FancyArrowPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.mitbih_pipeline import bandpass  # noqa: E402

INK = "#172530"
TEAL = "#2e6860"
RUST = "#955449"
BLUE = "#44647e"
GOLD = "#8b702f"
RULE = "#d3dcda"


def _save(fig: plt.Figure, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=230, bbox_inches="tight", pad_inches=0.12, facecolor="white")
    plt.close(fig)
    return out


def _box(ax, x: float, y: float, number: int, title: str, detail: str, color: str) -> None:
    width, height = 2.15, 1.04
    ax.add_patch(Rectangle((x, y), width, height, facecolor="white", edgecolor=RULE, linewidth=0.9))
    ax.add_patch(Rectangle((x, y), 0.065, height, facecolor=color, edgecolor=color))
    ax.text(x + 0.18, y + 0.77, f"{number:02d}  {title}", color=INK, fontsize=9.5, weight="bold", va="center")
    ax.text(x + 0.18, y + 0.40, detail, color="#52656b", fontsize=8.5, va="center", linespacing=1.3)


def _arrow(ax, start: tuple[float, float], end: tuple[float, float]) -> None:
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=11, linewidth=1.2, color="#849497"))


def _workflow(out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8.2, 2.65))
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    ax.set(xlim=(-0.06, 9.91), ylim=(-0.10, 2.75))
    ax.axis("off")
    xs = (0, 2.55, 5.10, 7.65)
    top, bottom = 1.60, 0.10
    steps = [
        (1, "Acquire", "MIT-BIH records\nMLII lead", TEAL),
        (2, "Filter", "0.5-40 Hz\nzero-phase", BLUE),
        (3, "Detect + match", "XQRS peaks\nexpert N/V labels", RUST),
        (4, "Describe beats", "64 shape + 2 RR\n+ 4 amplitude", GOLD),
        (5, "Split subjects", "train / validation\n/ held-out test", BLUE),
        (6, "Fit model", "scaled, balanced\nlogistic regression", TEAL),
        (7, "Set threshold", "maximize PVC F1\non validation", GOLD),
        (8, "Evaluate", "test scores + peak\ndetection coverage", RUST),
    ]
    for x, step in zip(xs, steps[:4]):
        _box(ax, x, top, *step)
    for x, step in zip(reversed(xs), steps[4:]):
        _box(ax, x, bottom, *step)
    for i in range(3):
        _arrow(ax, (xs[i] + 2.18, top + 0.52), (xs[i + 1] - 0.07, top + 0.52))
        _arrow(ax, (xs[i + 1] - 0.04, bottom + 0.52), (xs[i] + 2.18, bottom + 0.52))
    _arrow(ax, (xs[-1] + 1.08, top - 0.02), (xs[-1] + 1.08, bottom + 1.08))
    return _save(fig, out)


def _signal(data_dir: Path, out: Path) -> Path:
    record_id = "106"
    source = data_dir / record_id
    if not all((data_dir / f"{record_id}.{ext}").exists() for ext in ("hea", "dat", "atr")):
        raise FileNotFoundError(f"Record {record_id} is required for the report figure; run the pipeline with --download")
    ann = wfdb.rdann(str(source), "atr")
    header = wfdb.rdheader(str(source))
    if "MLII" not in header.sig_name or header.fs != 360:
        raise ValueError(f"Unexpected MLII lead or sampling rate in record {record_id}")
    fs = int(header.fs)
    first_v = next(int(sample) for sample, symbol in zip(ann.sample, ann.symbol) if symbol == "V")
    start = max(0, first_v - 4 * fs)
    stop = start + 10 * fs
    margin = 3 * fs
    read_start = max(0, start - margin)
    read_stop = min(header.sig_len, stop + margin)
    record = wfdb.rdrecord(str(source), sampfrom=read_start, sampto=read_stop, channels=[header.sig_name.index("MLII")])
    filtered = bandpass(record.p_signal[:, 0], fs)
    trace = filtered[start - read_start : stop - read_start]
    t = np.arange(start, stop) / fs

    fig, ax = plt.subplots(figsize=(8.2, 2.85))
    fig.subplots_adjust(left=0.08, right=0.985, top=0.77, bottom=0.22)
    ax.plot(t, trace, linewidth=1.0, color=BLUE, label="Filtered MLII")
    for symbol, color, marker, label in [("N", TEAL, "o", "Reference N"), ("V", RUST, "D", "Reference V (PVC)")]:
        indices = [int(sample) for sample, kind in zip(ann.sample, ann.symbol) if start <= sample < stop and kind == symbol]
        if indices:
            x = np.array(indices) / fs
            y = np.interp(x, t, trace)
            ax.scatter(x, y, s=35 if symbol == "V" else 25, c=color, marker=marker, edgecolors="white", linewidths=0.7, zorder=4, label=label)
    fig.text(0.08, 0.95, "Held-out record 106: filtered MLII and expert beat positions", color=INK, fontsize=11, weight="bold", va="top")
    ax.set_xlabel("Time in record (seconds)", fontsize=9, color=INK)
    ax.set_ylabel("Amplitude (mV)", fontsize=9, color=INK)
    ax.set_xlim(t[0], t[-1])
    ax.grid(axis="x", color="#e2e9e7", linewidth=0.7)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8.5, colors="#52656b")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.01), ncol=3, frameon=False, fontsize=8.2, borderaxespad=0)
    return _save(fig, out)


def _split(results: dict, out: Path) -> Path:
    statistics = {row["record"]: row for row in results["record_statistics"]}
    names = ("Train", "Validation", "Test")
    keys = ("train", "validation", "test")
    ids = [results["split_records"][key] for key in keys]
    normal = np.array([sum(statistics[r]["normal"] for r in records) for records in ids])
    pvc = np.array([sum(statistics[r]["pvc"] for r in records) for records in ids])
    for i, key in enumerate(keys[1:], start=1):
        if int(normal[i] + pvc[i]) != int(results[key]["n"]):
            raise ValueError(f"Per-record counts disagree with {key} metrics")
    prevalence = 100 * pvc / (normal + pvc)

    fig, (left, right) = plt.subplots(1, 2, figsize=(8.2, 2.85), gridspec_kw={"width_ratios": [1.34, 1]})
    fig.subplots_adjust(left=0.075, right=0.98, bottom=0.22, top=0.82, wspace=0.32)
    x = np.arange(3)
    normal_k, pvc_k = normal / 1000, pvc / 1000
    left.bar(x, normal_k, color=TEAL, width=0.62, label="Normal (N)")
    left.bar(x, pvc_k, bottom=normal_k, color=RUST, width=0.62, label="PVC (V)")
    for i in x:
        left.text(i, (normal_k[i] + pvc_k[i]) + 0.8, f"{normal[i] + pvc[i]:,}\n{len(ids[i])} records", ha="center", va="bottom", fontsize=8, color=INK)
    left.set_ylim(0, max(normal_k + pvc_k) * 1.19)
    left.set_ylabel("Analyzed beats (thousands)", fontsize=8.5, color=INK)
    left.set_title("Matched N/V beats by subject split", loc="left", fontsize=10.5, weight="bold", color=INK)
    left.set_xticks(x, names)
    left.legend(loc="upper right", frameon=False, fontsize=8)

    bars = right.bar(x, prevalence, color=[BLUE, GOLD, RUST], width=0.62)
    for bar, rate in zip(bars, prevalence):
        right.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.35, f"{rate:.1f}%", ha="center", va="bottom", fontsize=8.5, weight="bold", color=INK)
    right.set_ylim(0, max(prevalence) * 1.28)
    right.set_ylabel("PVC share of analyzed beats (%)", fontsize=8.5, color=INK)
    right.set_title("Class prevalence differs by split", loc="left", fontsize=10.5, weight="bold", color=INK)
    right.set_xticks(x, names)
    for ax in (left, right):
        ax.grid(axis="y", color="#e1e9e6", linewidth=0.7)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8, colors="#52656b")
    return _save(fig, out)


def _dashboard(out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8.2, 1.8))
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    ax.set(xlim=(-0.06, 9.91), ylim=(-0.10, 1.85))
    ax.axis("off")
    steps = [
        (1, "Inputs", "results.json + PNGs\n4 held-out records", TEAL),
        (2, "Build", "filtered excerpts\n120 s at 180 Hz", GOLD),
        (3, "Package", "self-contained\ndashboard.html", BLUE),
        (4, "Explore", "default browser\nno server", RUST),
    ]
    xs = (0, 2.55, 5.10, 7.65)
    for x, step in zip(xs, steps):
        _box(ax, x, 0.50, *step)
    for i in range(3):
        _arrow(ax, (xs[i] + 2.18, 1.02), (xs[i + 1] - 0.07, 1.02))
    return _save(fig, out)


def build_figures(results: dict, data_dir: Path, out_dir: Path) -> dict[str, Path]:
    """Return reproducible figure paths for the two PDF documents."""
    out_dir.mkdir(parents=True, exist_ok=True)
    return {
        "workflow": _workflow(out_dir / "workflow.png"),
        "signal": _signal(data_dir, out_dir / "signal_record_106.png"),
        "split": _split(results, out_dir / "subject_split.png"),
        "dashboard": _dashboard(out_dir / "dashboard_flow.png"),
    }
