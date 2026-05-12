#!/usr/bin/env python3
"""
Convert Pensieve-style raw traces into emulator/HAS-ready JSON: one array of
throughput samples in kbps (same convention as trace_loader / train merge).

Supported inputs (auto-detected per file):
  - JSON array of numbers (passed through)
  - Pensieve simulation cooked: time_s  throughput_Mbit/s  (2+ columns)
  - FCC post-load_webget_data: one column, bytes/sec
  - Norway HSDPA 3-column cooked (time_ms, bytes, recv_time_ms) — legacy layout
  - Norway/Simula & Belgium 6-column logs: ... bytes recv_time_ms at indices 4,5
  - Mahimahi drain trace: one integer timestamp (ms) per line → 1s buckets → kbps
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path


def _parse_floats(line: str) -> list[float] | None:
    parts = re.split(r"[\s,]+", line.strip())
    if not parts or parts[0].startswith("#"):
        return None
    out: list[float] = []
    for p in parts:
        try:
            out.append(float(p))
        except ValueError:
            return None
    return out


def _mahimahi_ms_to_kbps_series(lines: list[str]) -> list[float] | None:
    """Return kbps per 1s bucket from mahimahi timestamps (ms), or None if not mahimahi."""
    ts: list[int] = []
    for line in lines[:500]:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 1:
            return None
        tok = parts[0]
        if not tok.lstrip("-").isdigit():
            return None
        ts.append(int(tok))
    if len(ts) < 50:
        return None
    # Relative ms from trace start; avoid mistaking unix epoch columns for mahimahi.
    if ts[0] > 10_000_000:
        return None
    # mahimahi: non-decreasing ms stamps
    if any(ts[i] > ts[i + 1] for i in range(min(len(ts) - 1, 200))):
        return None
    # full file parse
    stamps: list[int] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 1:
            return None
        tok = parts[0]
        if not tok.lstrip("-").isdigit():
            return None
        stamps.append(int(tok))
    if not stamps:
        return None
    last_sec = stamps[-1] // 1000
    buckets = [0] * (last_sec + 1)
    for ms in stamps:
        buckets[ms // 1000] += 1
    pkt_bytes = 1500.0
    return [c * pkt_bytes * 8.0 / 1000.0 for c in buckets]


def _convert_lines(lines: list[str]) -> list[float]:
    stripped = "\n".join(lines).strip()
    if stripped.startswith("["):
        arr = json.loads(stripped)
        if isinstance(arr, list):
            return [float(x) for x in arr if isinstance(x, (int, float)) or str(x).replace(".", "", 1).isdigit()]

    non_empty = [ln for ln in lines if ln.strip() and not ln.strip().startswith("#")]
    if not non_empty:
        return []

    mm = _mahimahi_ms_to_kbps_series(non_empty)
    if mm is not None and len(mm) >= 2:
        return mm

    # Try 6-column Simula/Belgium before 2-column cooked (both have len>=2).
    kbps_six: list[float] = []
    for ln in non_empty:
        nums = _parse_floats(ln)
        if nums is None or len(nums) < 6:
            kbps_six = []
            break
        b, rt = nums[4], nums[5]
        if rt <= 0:
            continue
        kbps_six.append(b * 8.0 / rt)
    if len(kbps_six) >= 2:
        return kbps_six

    # Try 3-column Norway cooked
    kbps_three: list[float] = []
    for ln in non_empty:
        nums = _parse_floats(ln)
        if nums is None or len(nums) < 3:
            kbps_three = []
            break
        b, rt = nums[1], nums[2]
        if rt <= 0:
            continue
        kbps_three.append(b * 8.0 / rt)
    if len(kbps_three) >= 2:
        return kbps_three

    # Try 2-column cooked (time + Mbit/s)
    kbps_two: list[float] = []
    for ln in non_empty:
        nums = _parse_floats(ln)
        if nums is None or len(nums) < 2:
            kbps_two = []
            break
        kbps_two.append(nums[1] * 1000.0)
    if len(kbps_two) >= 2:
        return kbps_two

    # Single column: FCC bytes/sec (typically large) vs already kbps
    singles: list[float] = []
    for ln in non_empty:
        nums = _parse_floats(ln)
        if nums is None or len(nums) != 1:
            singles = []
            break
        singles.append(nums[0])
    if len(singles) >= 2:
        med = statistics.median(singles)
        if med >= 5000.0:
            return [v * 8.0 / 1000.0 for v in singles]
        return singles

    raise ValueError("unrecognized trace format")


def convert_file(src: Path) -> list[float]:
    text = src.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    return _convert_lines(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inputs", nargs="+", type=Path, help="Raw trace files or directories")
    ap.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Directory for output <stem>.json files",
    )
    ap.add_argument(
        "--glob",
        default="*.log",
        help="When input is a directory, match files by glob (default: *.log)",
    )
    args = ap.parse_args()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    files: list[Path] = []
    for inp in args.inputs:
        if inp.is_file():
            files.append(inp)
        elif inp.is_dir():
            files.extend(sorted(inp.rglob(args.glob)))
        else:
            raise SystemExit(f"not found: {inp}")

    ok = 0
    for src in files:
        if not src.is_file():
            continue
        try:
            series = convert_file(src)
        except Exception as e:
            print(f"SKIP {src}: {e}")
            continue
        if len(series) < 2:
            print(f"SKIP {src}: too_few_samples")
            continue
        stem = re.sub(r"[^\w.\-]+", "_", src.stem)[:120]
        out = out_dir / f"{stem}.json"
        out.write_text(json.dumps(series), encoding="utf-8")
        print(f"OK {src.name} -> {out.name} ({len(series)} samples)")
        ok += 1
    if ok == 0:
        raise SystemExit("no files converted")


if __name__ == "__main__":
    main()
