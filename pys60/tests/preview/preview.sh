#!/bin/sh
# Renders RetroStore's screens to PNGs (needs python3 + Pillow and Noto Sans).
#   sh tests/preview/preview.sh [out_dir] [catalog.txt] [site media dir]
set -e
cd "$(dirname "$0")"
OUT=${1:-/tmp/retrostore-preview}
CAT=${2:-/home/manoja/RetroArchive/dist/catalog.txt}
MEDIA=${3:-/home/manoja/RetroArchive/public/media}
mkdir -p "$OUT"
python3 widths.py "$OUT/widths.json"
RT_WIDTHS="$OUT/widths.json" RT_OUT="$OUT" RT_CATALOG="$CAT" RT_MEDIA="$MEDIA" ../../../tools/mamba/py27/bin/python2 preview.py
python3 render.py "$OUT/screens.json" "$OUT"
