#!/usr/bin/env python3
"""Merge network_traces/intermediate/pensieve_train/train cooked traces into one JSON kbps series for the emulator."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def parse_cooked_line(line: str) -> tuple[float, float] | None:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    parts = re.split(r"[\s,]+", line)
    if len(parts) < 2:
        return None
    try:
        return float(parts[0]), float(parts[1])
    except ValueError:
        return None


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    doctor_root = repo_root.parent
    default_train = doctor_root / "network_traces" / "intermediate" / "pensieve_train" / "train"
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--train-dir",
        type=Path,
        default=default_train,
        help="Directory with cooked traces: each line time_s throughput_Mbit/s.",
    )
    ap.add_argument(
        "--out-json",
        type=Path,
        default=repo_root
        / "intermediate"
        / "pensieve_train"
        / "original_traces_train_merged_throughput_kbps.json",
    )
    ap.add_argument(
        "--out-meta",
        type=Path,
        default=repo_root
        / "intermediate"
        / "pensieve_train"
        / "original_traces_train_merged_throughput_kbps.meta.json",
    )
    args = ap.parse_args()

    train_dir: Path = args.train_dir
    out_json: Path = args.out_json
    out_meta: Path = args.out_meta
    out_json.parent.mkdir(parents=True, exist_ok=True)

    if not train_dir.is_dir():
        raise SystemExit(f"train directory not found: {train_dir}")

    merged: list[float] = []
    manifest: list[dict] = []
    skipped: list[dict] = []

    for p in sorted(train_dir.iterdir(), key=lambda x: x.name):
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            skipped.append({"file": p.name, "reason": str(e)})
            continue
        kbps: list[float] = []
        t_last = 0.0
        for line in text.splitlines():
            parsed = parse_cooked_line(line)
            if parsed is None:
                continue
            t_last, mbps = parsed
            kbps.append(mbps * 1000.0)
        if len(kbps) < 2:
            skipped.append({"file": p.name, "reason": "too_few_samples"})
            continue
        merged.extend(kbps)
        manifest.append({"file": p.name, "samples": len(kbps), "last_timestamp_s": round(t_last, 6)})

    if not merged:
        raise SystemExit(f"no valid traces found under {train_dir}")

    meta = {
        "schema": "throughput_kbps_series_json_v1",
        "source_dir": str(train_dir.resolve()),
        "total_samples": len(merged),
        "implied_duration_s_emulator": len(merged),
        "files_merged": len(manifest),
        "manifest": manifest,
        "skipped": skipped,
    }

    out_json.write_text(json.dumps(merged), encoding="utf-8")
    out_meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"wrote {out_json} ({len(merged)} samples)")
    print(f"wrote {out_meta}")


if __name__ == "__main__":
    main()
