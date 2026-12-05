#!/usr/bin/env bash
# Build isim from source (a pinned tag of upstream, plus orchard's patch branch if present).
#   scripts/build-isim.sh [SRC_DIR] [REF]
# SRC_DIR defaults to /root/work/isim, REF to v0.36.0. Reuses third_party/ from an existing
# checkout when ORCHARD_ISIM_THIRD_PARTY points at one (saves the pinned-source download).
set -euo pipefail
. "$(dirname "$0")/env.sh"
SRC=${1:-/root/work/isim}
REF=${2:-v0.36.0}
if [ ! -d "$SRC/.git" ]; then
  git clone --quiet https://github.com/kolabs-dev/isim "$SRC"
fi
cd "$SRC"
git fetch --quiet --tags origin
git rev-parse --verify --quiet "$REF" >/dev/null || git fetch --quiet origin "$REF"
if [ -n "${ORCHARD_ISIM_THIRD_PARTY:-}" ] && [ ! -d third_party ] && [ -d "$ORCHARD_ISIM_THIRD_PARTY" ]; then
  cp -a "$ORCHARD_ISIM_THIRD_PARTY" third_party
fi
echo "building isim at $(git describe --tags --always) in $SRC"
python3 isim/build.py fetch
ISIM_WERROR=${ISIM_WERROR:-0} python3 isim/build.py
echo "BUILD_OK $(git rev-parse HEAD)"
