#!/bin/sh
# Download a short, free-licensed street video to use as the demo input.
#
# Source : Intel IoT DevKit sample videos, "person-bicycle-car-detection.mp4"
# License: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)
# Pinned to a fixed commit and verified with SHA-256 so the content cannot change.
#
# Usage (inside the backend container): sh scripts/download_sample.sh [destination]
set -eu

URL="https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/57978890822836f2b4743852f04f62fc511757e4/person-bicycle-car-detection.mp4"
SHA256="452b11b7e0efbd019f1d9570d0c790e90416ad4ad29eec6003872d08443140ef"
DEST="${1:-samples/demo.mp4}"

if [ -f "$DEST" ] && echo "$SHA256  $DEST" | sha256sum -c --status; then
  echo "Sample video already present: $DEST"
  exit 0
fi

mkdir -p "$(dirname "$DEST")"
echo "Downloading sample video (about 6 MB)..."
python3 - "$URL" "$DEST.part" <<'PY'
import shutil
import sys
import urllib.request

url, dest = sys.argv[1], sys.argv[2]
with urllib.request.urlopen(url, timeout=60) as response, open(dest, "wb") as out:
    shutil.copyfileobj(response, out)
PY

if ! echo "$SHA256  $DEST.part" | sha256sum -c --status; then
  rm -f "$DEST.part"
  echo "Checksum mismatch: the download was corrupted or changed. Nothing was saved." >&2
  exit 1
fi
mv "$DEST.part" "$DEST"
echo "Saved $DEST"
