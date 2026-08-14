#!/usr/bin/env python3
"""
Generate PNG plots summarizing cooked network traces (throughput_kbps series).

Reads cooked JSON arrays under cooked_traces/{belgium,hsdpa,train}/, classifies
each file into a corpus type (Belgium 4G, Norway HSDPA, FCC MBA), and writes:

  plots/
    summary_stats.csv
    duration_by_type.png
    throughput_extrema_by_type.png
    duration_vs_mean_scatter.png
    samples/<type>/*.png

Duration assumes one sample per second (Pensieve / framework convention).

Usage (from network_traces/):
  python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements-plots.txt
  .venv/bin/python scripts/plot_cooked_trace_stats.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
COOKED_DEFAULT = REPO_ROOT / "cooked_traces"
PLOTS_DEFAULT = REPO_ROOT / "plots"
SAMPLE_DT_S = 1.0

# Skip merge sidecars / non-trace payloads under cooked_traces/train/
SKIP_NAME_SUBSTR = (
    "original_traces_train_merged",
    ".meta.json",
)

TYPE_ORDER = ("belgium_4g", "norway_hsdpa", "fcc_mba")
TYPE_LABEL = {
    "belgium_4g": "Belgium 4G/LTE",
    "norway_hsdpa": "Norway HSDPA",
    "fcc_mba": "FCC MBA",
}
TYPE_COLOR = {
    "belgium_4g": "#1b9e77",
    "norway_hsdpa": "#d95f02",
    "fcc_mba": "#7570b3",
}

_NORWAY_PREFIX = re.compile(
    r"^(bus|tram|metro|ferry|car|train)\.",
    re.IGNORECASE,
)
_FCC_NAME = re.compile(r"^trace_.*http", re.IGNORECASE)


@dataclass(frozen=True)
class TraceStats:
    path: Path
    corpus_dir: str
    trace_type: str
    name: str
    n_samples: int
    duration_s: float
    min_kbps: float
    max_kbps: float
    mean_kbps: float
    p50_kbps: float
    series: tuple[float, ...]


def classify_trace(corpus_dir: str, filename: str) -> str | None:
    """Map cooked file to a semantic corpus type."""
    stem = Path(filename).name
    if corpus_dir == "belgium":
        return "belgium_4g"
    if corpus_dir == "hsdpa":
        return "norway_hsdpa"
    if corpus_dir == "train":
        if _FCC_NAME.search(stem) or "_http---" in stem:
            return "fcc_mba"
        if _NORWAY_PREFIX.match(stem) or stem.startswith("report."):
            return "norway_hsdpa"
        # Pensieve train merge leftovers that look like Norway reports
        if "report." in stem:
            return "norway_hsdpa"
        return None
    return None


def should_skip(path: Path) -> bool:
    name = path.name
    if not name.endswith(".json"):
        return True
    return any(s in name for s in SKIP_NAME_SUBSTR)


def load_series(path: Path) -> list[float] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(raw, list) or not raw:
        return None
    series: list[float] = []
    for v in raw:
        try:
            series.append(float(v))
        except (TypeError, ValueError):
            continue
    return series or None


def collect_traces(cooked_root: Path) -> list[TraceStats]:
    out: list[TraceStats] = []
    for corpus_dir in ("belgium", "hsdpa", "train"):
        folder = cooked_root / corpus_dir
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            if should_skip(path):
                continue
            series = load_series(path)
            if series is None:
                continue
            t = classify_trace(corpus_dir, path.name)
            if t is None:
                continue
            arr = np.asarray(series, dtype=float)
            out.append(
                TraceStats(
                    path=path,
                    corpus_dir=corpus_dir,
                    trace_type=t,
                    name=path.stem,
                    n_samples=int(arr.size),
                    duration_s=float(arr.size) * SAMPLE_DT_S,
                    min_kbps=float(np.min(arr)),
                    max_kbps=float(np.max(arr)),
                    mean_kbps=float(np.mean(arr)),
                    p50_kbps=float(np.median(arr)),
                    series=tuple(float(x) for x in arr),
                )
            )
    return out


def write_summary_csv(rows: list[TraceStats], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "trace_type",
        "corpus_dir",
        "name",
        "n_samples",
        "duration_s",
        "min_kbps",
        "max_kbps",
        "mean_kbps",
        "p50_kbps",
        "rel_path",
    ]
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(
                {
                    "trace_type": r.trace_type,
                    "corpus_dir": r.corpus_dir,
                    "name": r.name,
                    "n_samples": r.n_samples,
                    "duration_s": f"{r.duration_s:.3f}",
                    "min_kbps": f"{r.min_kbps:.6f}",
                    "max_kbps": f"{r.max_kbps:.6f}",
                    "mean_kbps": f"{r.mean_kbps:.6f}",
                    "p50_kbps": f"{r.p50_kbps:.6f}",
                    "rel_path": str(r.path.relative_to(REPO_ROOT)),
                }
            )


def _grouped(rows: list[TraceStats]) -> dict[str, list[TraceStats]]:
    g: dict[str, list[TraceStats]] = {k: [] for k in TYPE_ORDER}
    for r in rows:
        if r.trace_type in g:
            g[r.trace_type].append(r)
    return g


def _boxplot(ax, groups: dict[str, list[TraceStats]], attr: str, ylabel: str, title: str) -> None:
    data = []
    labels = []
    colors = []
    for key in TYPE_ORDER:
        vals = [getattr(r, attr) for r in groups[key]]
        if not vals:
            continue
        data.append(vals)
        labels.append(f"{TYPE_LABEL[key]}\n(n={len(vals)})")
        colors.append(TYPE_COLOR[key])
    if not data:
        ax.set_visible(False)
        return
    bp = ax.boxplot(data, tick_labels=labels, patch_artist=True, showfliers=True)
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.55)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, axis="y", alpha=0.3)


def plot_duration_by_type(groups: dict[str, list[TraceStats]], out: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 5))
    _boxplot(ax, groups, "duration_s", "Duration (s)", "Trace duration by type")
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_extrema_by_type(groups: dict[str, list[TraceStats]], out: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    _boxplot(axes[0], groups, "min_kbps", "Min throughput (kbps)", "Minimum rate")
    _boxplot(axes[1], groups, "max_kbps", "Max throughput (kbps)", "Maximum rate")
    _boxplot(axes[2], groups, "mean_kbps", "Mean throughput (kbps)", "Mean rate")
    # Belgium peaks can dwarf others — still useful; log y for max/mean
    for ax in (axes[1], axes[2]):
        ax.set_yscale("log")
    fig.suptitle("Throughput statistics by trace type", y=1.02, fontsize=12)
    fig.tight_layout()
    fig.savefig(out, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_duration_vs_mean(rows: list[TraceStats], out: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    for key in TYPE_ORDER:
        subset = [r for r in rows if r.trace_type == key]
        if not subset:
            continue
        ax.scatter(
            [r.duration_s for r in subset],
            [r.mean_kbps for r in subset],
            s=28,
            alpha=0.75,
            c=TYPE_COLOR[key],
            label=f"{TYPE_LABEL[key]} (n={len(subset)})",
            edgecolors="none",
        )
    ax.set_xlabel("Duration (s)")
    ax.set_ylabel("Mean throughput (kbps)")
    ax.set_yscale("log")
    ax.set_title("Duration vs mean throughput")
    ax.grid(True, alpha=0.3)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_type_dashboard(groups: dict[str, list[TraceStats]], out: Path) -> None:
    """One-page overview: counts + duration / min / max / mean."""
    fig = plt.figure(figsize=(12, 8))
    gs = fig.add_gridspec(2, 2, hspace=0.35, wspace=0.28)

    # Counts + text table of aggregates
    ax0 = fig.add_subplot(gs[0, 0])
    counts = [len(groups[k]) for k in TYPE_ORDER]
    bars = ax0.bar(
        [TYPE_LABEL[k] for k in TYPE_ORDER],
        counts,
        color=[TYPE_COLOR[k] for k in TYPE_ORDER],
        alpha=0.8,
    )
    ax0.set_ylabel("Number of traces")
    ax0.set_title("Corpus size by type")
    ax0.bar_label(bars, padding=2)
    ax0.grid(True, axis="y", alpha=0.3)

    ax1 = fig.add_subplot(gs[0, 1])
    _boxplot(ax1, groups, "duration_s", "Duration (s)", "Duration")

    ax2 = fig.add_subplot(gs[1, 0])
    _boxplot(ax2, groups, "min_kbps", "Min (kbps)", "Minimum throughput")

    ax3 = fig.add_subplot(gs[1, 1])
    _boxplot(ax3, groups, "max_kbps", "Max (kbps)", "Maximum throughput")
    ax3.set_yscale("log")

    fig.suptitle("Cooked traces overview (sample interval = 1 s)", fontsize=13)
    fig.savefig(out, dpi=160, bbox_inches="tight")
    plt.close(fig)


def _pick_samples(group: list[TraceStats], n: int = 4) -> list[TraceStats]:
    if not group:
        return []
    if len(group) <= n:
        return list(group)
    # Diverse picks: shortest, longest, lowest mean, highest mean
    by_dur = sorted(group, key=lambda r: r.duration_s)
    by_mean = sorted(group, key=lambda r: r.mean_kbps)
    picks = [by_dur[0], by_dur[-1], by_mean[0], by_mean[-1]]
    # Deduplicate while preserving order
    seen: set[str] = set()
    out: list[TraceStats] = []
    for p in picks:
        if p.name not in seen:
            seen.add(p.name)
            out.append(p)
    # Fill with mid-duration if needed
    mid = by_dur[len(by_dur) // 2]
    if mid.name not in seen and len(out) < n:
        out.append(mid)
    return out[:n]


def plot_sample_series(groups: dict[str, list[TraceStats]], samples_dir: Path) -> None:
    samples_dir.mkdir(parents=True, exist_ok=True)
    for key in TYPE_ORDER:
        g = groups[key]
        picks = _pick_samples(g, n=4)
        if not picks:
            continue
        type_dir = samples_dir / key
        type_dir.mkdir(parents=True, exist_ok=True)
        n = len(picks)
        fig, axes = plt.subplots(n, 1, figsize=(10, 2.2 * n), sharex=False)
        if n == 1:
            axes = [axes]
        for ax, tr in zip(axes, picks):
            t = np.arange(tr.n_samples) * SAMPLE_DT_S
            y = np.asarray(tr.series, dtype=float)
            ax.plot(t, y, color=TYPE_COLOR[key], lw=0.9)
            ax.set_ylabel("kbps")
            ax.set_title(
                f"{tr.name}  |  dur={tr.duration_s:.0f}s  "
                f"min={tr.min_kbps:.1f}  max={tr.max_kbps:.1f}  mean={tr.mean_kbps:.1f}",
                fontsize=9,
            )
            ax.grid(True, alpha=0.3)
        axes[-1].set_xlabel("Time (s)")
        fig.suptitle(f"Sample series — {TYPE_LABEL[key]}", fontsize=12)
        fig.tight_layout()
        fig.savefig(type_dir / "examples.png", dpi=160)
        plt.close(fig)

        # Also one PNG per sample for gallery / paper figures
        for tr in picks:
            fig, ax = plt.subplots(figsize=(9, 3))
            t = np.arange(tr.n_samples) * SAMPLE_DT_S
            ax.plot(t, np.asarray(tr.series), color=TYPE_COLOR[key], lw=0.9)
            ax.set_xlabel("Time (s)")
            ax.set_ylabel("Throughput (kbps)")
            ax.set_title(
                f"{TYPE_LABEL[key]}: {tr.name}\n"
                f"duration={tr.duration_s:.0f}s, "
                f"min={tr.min_kbps:.1f} kbps, max={tr.max_kbps:.1f} kbps, "
                f"mean={tr.mean_kbps:.1f} kbps"
            )
            ax.grid(True, alpha=0.3)
            fig.tight_layout()
            safe = re.sub(r"[^\w.\-]+", "_", tr.name)[:120]
            fig.savefig(type_dir / f"{safe}.png", dpi=160)
            plt.close(fig)


def print_console_summary(groups: dict[str, list[TraceStats]]) -> None:
    print("Trace type summary (duration = n_samples × 1 s)")
    print("-" * 72)
    for key in TYPE_ORDER:
        g = groups[key]
        if not g:
            print(f"{TYPE_LABEL[key]}: n=0")
            continue
        durs = np.array([r.duration_s for r in g])
        mins = np.array([r.min_kbps for r in g])
        maxs = np.array([r.max_kbps for r in g])
        means = np.array([r.mean_kbps for r in g])
        print(
            f"{TYPE_LABEL[key]}: n={len(g)}\n"
            f"  duration_s  min/median/max = {durs.min():.0f} / {np.median(durs):.0f} / {durs.max():.0f}\n"
            f"  min_kbps    min/median/max = {mins.min():.1f} / {np.median(mins):.1f} / {mins.max():.1f}\n"
            f"  max_kbps    min/median/max = {maxs.min():.1f} / {np.median(maxs):.1f} / {maxs.max():.1f}\n"
            f"  mean_kbps   min/median/max = {means.min():.1f} / {np.median(means):.1f} / {means.max():.1f}"
        )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--cooked-root",
        type=Path,
        default=COOKED_DEFAULT,
        help="Root with belgium/, hsdpa/, train/ cooked JSON folders",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=PLOTS_DEFAULT,
        help="Output directory for PNG/CSV (default: <repo>/plots)",
    )
    p.add_argument(
        "--no-samples",
        action="store_true",
        help="Skip per-type sample time-series PNGs",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    cooked = args.cooked_root.resolve()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = collect_traces(cooked)
    if not rows:
        print(f"No cooked traces found under {cooked}")
        return 1

    groups = _grouped(rows)
    write_summary_csv(rows, out_dir / "summary_stats.csv")
    plot_type_dashboard(groups, out_dir / "overview_by_type.png")
    plot_duration_by_type(groups, out_dir / "duration_by_type.png")
    plot_extrema_by_type(groups, out_dir / "throughput_extrema_by_type.png")
    plot_duration_vs_mean(rows, out_dir / "duration_vs_mean_scatter.png")
    if not args.no_samples:
        plot_sample_series(groups, out_dir / "samples")

    print_console_summary(groups)
    print(f"\nWrote plots to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
