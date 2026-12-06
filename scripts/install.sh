#!/usr/bin/env bash
# orchard installer: reproducible, idempotent, no Apple software.
#
#   scripts/install.sh [--prefix DIR] [--isim VERSION] [--from-source [REF]] [--yes] [--ci] [--dry-run]
#
# Installs into $PREFIX (default /opt/orchard):
#   isim/<version>   the isim release (clean-room iOS SDK + simulator), checksum-verified
#   bin/isim         isim's command;  bin/ios, bin/orchard-mcp  orchard's launchers
#   venv/            Python for the harness (numpy, pillow, scikit-image, pytest)
# and makes sure the build toolchain isim needs is present: LLVM clang/lld >= 21 and Swift 6.2.4 (installed by
# `isim toolchain install`, which verifies swift.org's GPG signature).
#
# --from-source [REF]  build isim from source (upstream tag REF, default the pinned version) instead of the release;
#                      with ORCHARD_ISIM_PATCHES=DIR a branch of patches (e.g. orchard/fixes) is used.
# --ci                 non-interactive (implies --yes), used by .github/workflows/ci.yml.
set -euo pipefail

PREFIX=${ORCHARD_PREFIX:-/opt/orchard}
ISIM_VERSION=${ORCHARD_ISIM_VERSION:-0.36.0}
FROM_SOURCE=""
YES=0; DRY=0
HERE=$(cd "$(dirname "$0")/.." && pwd)

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX=$2; shift 2 ;;
    --isim) ISIM_VERSION=$2; shift 2 ;;
    --from-source) FROM_SOURCE=${2:-v$ISIM_VERSION}; if [ $# -gt 1 ] && [[ $2 != --* ]]; then shift; fi; shift ;;
    --yes|-y) YES=1; shift ;;
    --ci) YES=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) sed -n 2,17p "$0"; exit 0 ;;
    *) echo "install.sh: unknown option $1" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1morchard install:\033[0m %s\n' "$*"; }
run() { if [ $DRY = 1 ]; then printf '  would run: %s\n' "$*"; else "$@"; fi; }
SUDO=""; [ "$(id -u)" = 0 ] || SUDO=sudo

[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || { say "Linux x86_64 only (this is $(uname -s) $(uname -m)); macOS hosts only run reference benchmarks"; exit 1; }
. /etc/os-release 2>/dev/null || true
say "host: ${PRETTY_NAME:-unknown}$(grep -qi microsoft /proc/version && echo ' (WSL2)'), prefix $PREFIX, isim $ISIM_VERSION"

# --- system packages -------------------------------------------------------------------------------------
need_pkgs=()
for p in curl ca-certificates python3 python3-venv git fontconfig adwaita-icon-theme pkg-config; do
  dpkg -s "$p" >/dev/null 2>&1 || need_pkgs+=("$p")
done
for p in ffmpeg xvfb; do dpkg -s "$p" >/dev/null 2>&1 || need_pkgs+=("$p"); done
if [ -n "$FROM_SOURCE" ]; then
  for p in build-essential cmake ninja-build libcairo2-dev libpango1.0-dev librsvg2-dev libgdk-pixbuf-2.0-dev \
           libfontconfig-dev libsdl3-dev libssl-dev libcurl4-openssl-dev libsqlite3-dev libicu-dev libpcre2-dev \
           imagemagick libxml2-dev zlib1g-dev; do
    dpkg -s "$p" >/dev/null 2>&1 || need_pkgs+=("$p")
  done
fi
if [ ${#need_pkgs[@]} -gt 0 ]; then
  say "apt packages: ${need_pkgs[*]}"
  if [ $YES = 0 ] && [ $DRY = 0 ]; then read -r -p "install them with apt? [y/N] " a; [ "$a" = y ] || { say "skipped"; need_pkgs=(); }; fi
  [ ${#need_pkgs[@]} -gt 0 ] && run $SUDO apt-get update -q && run $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends "${need_pkgs[@]}"
fi

# --- LLVM clang/lld >= 21 (LLVM's own; a Swift toolchain's lld refuses to link for iOS) --------------------
llvm_ok=0
for v in 23 22 21; do
  if [ -x /usr/lib/llvm-$v/bin/clang ] && [ -x /usr/lib/llvm-$v/bin/ld64.lld ]; then llvm_ok=$v; break; fi
done
if [ $llvm_ok = 0 ]; then
  say "LLVM clang/lld 21+ not found: installing LLVM 22 from apt.llvm.org (its llvm.sh script)"
  run bash -c "curl -fsSL https://apt.llvm.org/llvm.sh -o /tmp/llvm.sh && $SUDO bash /tmp/llvm.sh 22 && $SUDO apt-get install -y lld-22"
  llvm_ok=22
fi
say "LLVM: /usr/lib/llvm-$llvm_ok"

# --- isim -----------------------------------------------------------------------------------------------
run $SUDO mkdir -p "$PREFIX/bin"
[ $DRY = 1 ] || $SUDO chown "$(id -u):$(id -g)" "$PREFIX" "$PREFIX/bin"
if [ -n "$FROM_SOURCE" ]; then
  say "building isim from source ($FROM_SOURCE) in $PREFIX/src/isim (about 15 minutes on 20 threads)"
  run env ORCHARD_PREFIX="$PREFIX" bash "$HERE/scripts/build-isim.sh" "$PREFIX/src/isim" "$FROM_SOURCE"
  run ln -sfn "$PREFIX/src/isim/isim/out/bin/isim" "$PREFIX/bin/isim"
elif [ -x "$PREFIX/isim/$ISIM_VERSION/bin/isim" ]; then
  say "isim $ISIM_VERSION already installed"
  run ln -sfn "$PREFIX/isim/$ISIM_VERSION/bin/isim" "$PREFIX/bin/isim"
else
  name=isim-$ISIM_VERSION-linux-x86_64
  url=https://github.com/kolabs-dev/isim/releases/download/v$ISIM_VERSION/$name.tar.gz
  tmp=$(mktemp -d)
  say "downloading $url"
  run curl -fL --retry 4 -o "$tmp/$name.tar.gz" "$url"
  run curl -fsSL --retry 4 -o "$tmp/$name.tar.gz.sha256" "$url.sha256"
  run bash -c "cd '$tmp' && sha256sum -c --quiet '$name.tar.gz.sha256'"
  run mkdir -p "$PREFIX/isim"
  run tar -xzf "$tmp/$name.tar.gz" -C "$tmp"
  run mv "$tmp/$name" "$PREFIX/isim/$ISIM_VERSION"
  run ln -sfn "$ISIM_VERSION" "$PREFIX/isim/current"
  run ln -sfn "$PREFIX/isim/current/bin/isim" "$PREFIX/bin/isim"
  rm -rf "$tmp"
fi

# --- Swift 6.2.4 (exactly: isim's SDK modules are built with it) --------------------------------------------
if [ $DRY = 1 ]; then
  say "would check: isim toolchain status (installs Swift 6.2.4 with 'isim toolchain install' when missing)"
elif ! "$PREFIX/bin/isim" toolchain status 2>/dev/null | grep -q "6.2.4"; then
  say "installing Swift 6.2.4 (isim toolchain install: swiftly, or swift.org's GPG-verified tarball)"
  "$PREFIX/bin/isim" toolchain install
fi

# --- libpython 3.12 for Swift 6.2.4's LLDB (ios debug), only where the system has none ---------------------
# python-build-standalone (astral-sh, PSF + permissive licences), pinned and checksum-verified.
PBS_V=20261201
PBS_F="cpython-3.12.16+$PBS_V-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
PBS_SHA=9c494efad4224aa6f6ed2e0083ff26abd2a743c6698451fd99758974b453a617
if ls /usr/lib/x86_64-linux-gnu/libpython3.12.so.1.0 /usr/lib64/libpython3.12.so.1.0 >/dev/null 2>&1; then
  say "libpython3.12: provided by the system"
elif [ -f "$PREFIX/python3.12/lib/libpython3.12.so.1.0" ]; then
  say "libpython3.12: $PREFIX/python3.12"
else
  say "installing libpython3.12 for LLDB into $PREFIX/python3.12 (python-build-standalone $PBS_V)"
  tmp=$(mktemp -d)
  run curl -fsSL -o "$tmp/py.tar.gz" "https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_V/cpython-3.12.16%2B$PBS_V-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
  if [ $DRY = 0 ]; then
    echo "$PBS_SHA  $tmp/py.tar.gz" | sha256sum -c - >/dev/null || { echo "checksum mismatch for $PBS_F" >&2; exit 1; }
  fi
  run mkdir -p "$PREFIX/python3.12"
  run tar -xzf "$tmp/py.tar.gz" -C "$PREFIX/python3.12" --strip-components=1
  rm -rf "$tmp"
fi

# --- Python harness + launchers ------------------------------------------------------------------------------
if [ ! -x "$PREFIX/venv/bin/python" ]; then
  run python3 -m venv "$PREFIX/venv"
fi
run "$PREFIX/venv/bin/pip" install -q --upgrade pip
run "$PREFIX/venv/bin/pip" install -q numpy pillow scikit-image pytest
for cmd in ios orchard-mcp; do
  target=$PREFIX/bin/$cmd
  if [ $DRY = 1 ]; then echo "  would write $target"; continue; fi
  if [ "$cmd" = ios ]; then
    printf '#!/usr/bin/env bash\nORCHARD_PREFIX=%q exec %q "$@"\n' "$PREFIX" "$HERE/scripts/ios" > "$target"
  else
    printf '#!/usr/bin/env bash\nPYTHONPATH=%q exec %q -m orchard.mcp.server "$@"\n' "$HERE" "$PREFIX/venv/bin/python" > "$target"
  fi
  chmod +x "$target"
done

say "done. Add $PREFIX/bin to PATH (or: . $HERE/scripts/env.sh), then: ios doctor"
