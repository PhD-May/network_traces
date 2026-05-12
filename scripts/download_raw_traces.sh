#!/usr/bin/env bash
# Download FCC / Norway HSDPA / Belgium raw corpora into ./raw_traces/{fcc,hsdpa,belgium}/.
#
# Run from anywhere:
#   bash /path/to/network_traces/download_raw_traces.sh
#
# Env:
#   SKIP_EXTRACT=1  — only download, do not tar -xzf / unzip (faster retry)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
cd "$ROOT"
DATA="$ROOT/raw_traces"
mkdir -p "$DATA/fcc" "$DATA/hsdpa" "$DATA/belgium"

echo "== Belgium 4G/LTE (zip) -> $DATA/belgium"
if [[ ! -f "$DATA/belgium/logs_all.zip" ]]; then
  curl -fsSL -o "$DATA/belgium/logs_all.zip" "http://users.ugent.be/~jvdrhoof/dataset-4g/logs/logs_all.zip"
fi
if [[ "${SKIP_EXTRACT:-0}" != "1" ]]; then
  unzip -o "$DATA/belgium/logs_all.zip" -d "$DATA/belgium/extracted"
fi

echo "== Norway HSDPA (Simula mirror; UIO URL from Pensieve README is often 404)"
BASE="https://datasets.simula.no/downloads/hsdpa-tcp-logs"
for sub in \
  train.oslo-vestby train.vestby-oslo \
  bus.ljansbakken-jernbanetorget \
  tram.ljabru-jernbanetorget \
  metro.kalbakken-jernbanetorget; do
  echo "  fetching $sub ..."
  wget --no-check-certificate -q -r -np -l1 -A "*.log" -P "$DATA/hsdpa" "$BASE/$sub/" || true
done

echo "== FCC MBA raw (June 2016 tarball, ~2.4 GB) -> $DATA/fcc"
FCC_TAR="$DATA/fcc/data-raw-2016-jun.tar.gz"
# Direct link (Akamai may return 403 without a normal browser / residential IP).
FCC_URL_HTTP="http://data.fcc.gov/download/measuring-broadband-america/2016/data-raw-2016-jun.tar.gz"
FCC_PAGE="https://www.fcc.gov/reports-research/reports/measuring-broadband-america/raw-data-measuring-broadband-america-2016"

if [[ -f "$FCC_TAR" ]] && [[ ! -s "$FCC_TAR" ]]; then
  echo "  removing empty/failed tarball: $FCC_TAR"
  rm -f "$FCC_TAR"
fi

if [[ ! -f "$FCC_TAR" ]] || [[ ! -s "$FCC_TAR" ]]; then
  _ua="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
  if command -v curl >/dev/null 2>&1; then
    echo "  trying curl (HTTP + browser UA) ..."
    curl -fSL --retry 3 --retry-delay 2 -A "$_ua" -o "$FCC_TAR" "$FCC_URL_HTTP" || true
  fi
  if [[ ! -s "$FCC_TAR" ]] && command -v wget >/dev/null 2>&1; then
    echo "  trying wget (HTTP + browser UA) ..."
    wget -q --user-agent="$_ua" -O "$FCC_TAR" "$FCC_URL_HTTP" || true
  fi
fi

if [[ ! -s "$FCC_TAR" ]]; then
  echo "WARN: FCC tarball missing or empty at $FCC_TAR"
  echo "      Akamai often blocks scripted downloads (403). Save data-raw-2016-jun.tar.gz from:"
  echo "      $FCC_PAGE"
  rm -f "$FCC_TAR"
else
  echo "  FCC tarball OK ($(du -h "$FCC_TAR" | awk '{print $1}'))"
  if [[ "${SKIP_EXTRACT:-0}" != "1" ]]; then
    echo "  extracting (can take several minutes) ..."
    tar -xzf "$FCC_TAR" -C "$DATA/fcc"
  fi
fi

echo "Done. Layout: $ROOT/raw_traces/{fcc,hsdpa,belgium}  (+ $ROOT/original_traces/ for processed traces)"
