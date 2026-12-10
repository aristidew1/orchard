#!/usr/bin/env bash
# darlingserver's side of the IPC spin (docs/x86sim.md, "Mach IPC: the wake-ups", 2026-12-10): builds
# scripts/x86sim-dsspin.c into $DEPLOY/lib/libdsspin.so and links it into every darlingserver of the installed x86sim
# (patchelf --add-needed, the file replaced by a rename; the original kept once as darlingserver.orchard-orig). The
# translator's side is the patch x86sim/ipc-reply-spin.diff (build linux/arm64jit, swap libarm64jit.so).
#
#   scripts/x86sim-ipc-spin.sh install | remove | status
#
# The darlingservers: <X86SIM_DATA>/app/*/darling/bin, the per-tree copies the launcher mounts as /opt in a phone's
# namespace (~/.cache/x86sim/userns-opt-*/x86sim/darling/bin) and, with X86SIM_DARLING_TREES (space-separated Darling
# trees), those trees' bin. A darlingserver that is running is left as it is (Darling's launcher refuses a container
# whose server binary changed under it): stop its phone first. A phone uses the new binary from its next boot.
# Setting: $X86SIM_STATE/darlingserver-spin-us (the phone's state dir, ~/.local/share/x86sim/var/run-<phone>;
# microseconds, 0 off, re-read every second) or X86SIM_DSERVER_SPIN_US; default 100.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEPLOY=${X86SIM_DEPLOY:-$HOME/x86sim/deploy}
DATA=${X86SIM_DATA:-$HOME/.local/share/x86sim}
LIB=$DEPLOY/lib/libdsspin.so
say() { echo "[x86sim-ipc-spin] $*"; }

servers() {
    local f
    for f in "$DATA"/app/*/darling/bin/darlingserver "$HOME"/.cache/x86sim/userns-opt-*/x86sim/darling/bin/darlingserver; do
        [ -f "$f" ] && echo "$f"
    done
    for t in ${X86SIM_DARLING_TREES:-}; do [ -f "$t/bin/darlingserver" ] && echo "$t/bin/darlingserver"; done
    return 0
}

running() {   # the binary a running darlingserver was started from (same inode)
    local f=$1 p
    for p in $(pgrep -x darlingserver || true); do
        [ "$(stat -Lc %d:%i "/proc/$p/exe" 2>/dev/null)" = "$(stat -c %d:%i "$f")" ] && return 0
    done
    return 1
}

linked() { readelf -d "$1" 2>/dev/null | grep -q "NEEDED.*libdsspin.so"; }

case ${1:-status} in
install)
    command -v patchelf >/dev/null || { say "patchelf is needed (apt install patchelf)"; exit 1; }
    mkdir -p "$(dirname "$LIB")"
    cc -O2 -Wall -shared -fPIC -o "$LIB.new" "$here/x86sim-dsspin.c" -ldl
    mv -f "$LIB.new" "$LIB"
    say "built $LIB"
    for f in $(servers); do
        if running "$f"; then say "running, left as it is (stop its phone first): $f"; continue; fi
        [ -e "$f.orchard-orig" ] || cp -p "$f" "$f.orchard-orig"
        cp -p "$f.orchard-orig" "$f.new"
        patchelf --add-needed "$LIB" "$f.new"
        mv -f "$f.new" "$f"
        say "linked: $f"
    done ;;
remove)
    for f in $(servers); do
        [ -e "$f.orchard-orig" ] || continue
        if running "$f"; then say "running, left as it is (stop its phone first): $f"; continue; fi
        cp -p "$f.orchard-orig" "$f.new" && mv -f "$f.new" "$f" && rm -f "$f.orchard-orig"
        say "restored: $f"
    done ;;
status)
    for f in $(servers); do
        s=original; linked "$f" && s="spin linked"
        running "$f" && s="$s, running"
        echo "$s: $f"
    done ;;
*) echo "usage: $0 install | remove | status"; exit 2 ;;
esac
