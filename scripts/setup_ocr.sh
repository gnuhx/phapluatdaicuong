#!/usr/bin/env bash
# Download Vietnamese Tesseract data (about 12 MB). tesserocr wheels bundle Tesseract itself.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p tessdata
curl -fL --retry 3 -o tessdata/vie.traineddata \
  https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata
echo "OK: tessdata/vie.traineddata"
