#!/usr/bin/env python3
"""
Split FCC MBA *curr_webget*.csv into Pensieve-style per-session traces:
one file per (measurement_uid, target), each line = measured throughput in bytes/sec.

This mirrors pensieve/traces/fcc/load_webget_data.py (column indices).

Typical raw layout after extracting data-raw-2016-jun.tar.gz:
  traces/fcc/201606/curr_webget_2015_06.csv  (month in filename may differ).
"""

from __future__ import annotations

import argparse
import datetime
import re
from collections import defaultdict
from pathlib import Path


def _is_float_token(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


TIME_ORIGIN = datetime.datetime.utcfromtimestamp(0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv_path", type=Path, help="Path to curr_webget_*.csv")
    ap.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Directory for per-trace text files (one float bytes/sec per line)",
    )
    ap.add_argument(
        "--max-lines",
        type=int,
        default=0,
        help="If >0, stop after this many CSV rows (debug / smoke test)",
    )
    args = ap.parse_args()
    csv_path: Path = args.csv_path
    out_dir: Path = args.out_dir
    if not csv_path.is_file():
        raise SystemExit(f"CSV not found: {csv_path}")
    out_dir.mkdir(parents=True, exist_ok=True)

    bw_measurements: dict[tuple[str, str], list[str]] = defaultdict(list)
    line_counter = 0
    with csv_path.open("rb") as f:
        for raw in f:
            line = raw.decode("utf-8", errors="ignore")
            parse = line.split(",")
            if len(parse) < 7:
                continue
            uid = parse[0].strip()
            try:
                dtime = datetime.datetime.strptime(parse[1].strip(), "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
            _ = (dtime - TIME_ORIGIN).total_seconds()
            target = parse[2].strip()
            throughput = parse[6].strip()
            if not _is_float_token(throughput):
                continue
            bw_measurements[(uid, target)].append(throughput)
            line_counter += 1
            if args.max_lines and line_counter >= args.max_lines:
                break

    safe = re.compile(r"[^A-Za-z0-9._\-]+")

    for (uid, target), vals in bw_measurements.items():
        name = f"trace_{uid}_{target}"
        name = safe.sub("_", name)
        out_file = out_dir / name
        out_file.write_text("\n".join(vals) + "\n", encoding="utf-8")

    print(f"wrote {len(bw_measurements)} trace files under {out_dir}")


if __name__ == "__main__":
    main()
