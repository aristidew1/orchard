#!/usr/bin/env bash
# x86Sim v0.20.0 on a data root of its own (x020), beside x26 / x27 (0.11.0 + orchard's patches), which stay as they are.
#
# Upstream now has what orchard's patches brought (patches/README.md, "Upstream status"): iOS 26.x, the GPU on WSL2, the
# spinning darlingserver, FP16 in the translator. Three things are still built here:
#
#   - Dozen from x86sim/mesa's x86sim branch, which holds orchard's fixes: the AppImage ships no Dozen;
#   - libarm64jit with patches/x86sim/v020-dyld-sim-padding.diff: the release's places code in dyld_sim at an address of
#     iOS 27's, which is in iOS 26.5's __bss, so every process of an iOS 26.5 phone stops at its first strnlen;
#   - mtlvk with patches/x86sim/v020-mtlvk-discrete-copyback.diff: the release copies each frame back with a compute
#     kernel on any Dozen device, about 400 ms a frame on a discrete GPU, and the screen stands still.
#
# Steps:
#   1. fetch    the v0.20.0 AppImage (checked against the release's SHA256SUMS), extracted into $V/squashfs-root;
#   2. src      x86sim at v0.20.0 with the patches, dynarmic and metal2vulkan at the commits v0.20.0 pins, Boost's
#               headers (unpacked from Debian's package, not installed);
#   3. build    libarm64jit (CMake, clang, ThinLTO as the release) and mtlvk (cargo, release);
#   4. mesa     Dozen into $V/mesa/install, as the release's docs/REPOS.md builds it;
#   5. root     $V/data: x86sim.env for the GPU, the wrapper $X020, the runtimes copied from the installed data root,
#               and $V/dev, its own folder of build tool wrappers;
#   6. install  both into $V/data/app/0.20.0 (the release's kept as *.release). No phone may be running;
#   7. aot      the pre-translated images of both iOS versions (one phone each: orchard-iphone16pro-27 and -26);
#   8. default  makes it the x86sim `ios native` and `ios bench` use (~/x86sim/deploy/x86sim). `rollback` undoes this.
#
#   scripts/x86sim-v020.sh [all | fetch | src | build | mesa | root | install | aot | default | rollback]   (all: 1 to 7)
#
# Nothing here writes ~/.local/share/x86sim or ~/.cache/x86sim. Environment: X86SIM_V020 (/root/x86sim/v020),
# X020 (/root/x86sim/x020), X86SIM_RUNTIMES (the installed data root's runtimes/), JOBS (10), AOT_CPUS (3) and MEM
# (6G), the aot step's limits, CARGO (cargo), RUSTUP_HOME / CARGO_HOME. Licences: x86sim and the patches are GPL-3.0-or-later (mtlvk: GPL-2.0-or-later OR
# LGPL-3.0-or-later); Mesa MIT; the runtimes are Apple's, copied on this machine only.
set -euo pipefail
V=${X86SIM_V020:-/root/x86sim/v020}
X020=${X020:-/root/x86sim/x020}
VER=0.20.0
DYNARMIC=de8e2455b6da36b69c4a8256953e571483a5c178
M2V=3b83703904792739d82a4c1fcd9ef2cf6ce5c555
PATCHES="v020-dyld-sim-padding v020-mtlvk-discrete-copyback"
URL=https://github.com/x86sim/x86sim/releases/download/v$VER
RTS=${X86SIM_RUNTIMES:-$HOME/.local/share/x86sim/runtimes}
DEPLOY=${X86SIM_DEPLOY:-$HOME/x86sim/deploy}
SRC=$V/src/x86sim
DYN=$V/src/dynarmic
APP=$V/data/app/$VER
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
say() { echo "[x86sim-v020] $*"; }

step_fetch() {
    mkdir -p "$V/dl"
    cd "$V/dl"
    [ -f "x86sim-$VER-x86_64.AppImage" ] || curl -sSfL -o "x86sim-$VER-x86_64.AppImage" "$URL/x86sim-$VER-x86_64.AppImage"
    curl -sSfL -o SHA256SUMS "$URL/SHA256SUMS"
    sha256sum -c --ignore-missing SHA256SUMS
    chmod +x "x86sim-$VER-x86_64.AppImage"
    [ -d "$V/squashfs-root" ] || (cd "$V" && "$V/dl/x86sim-$VER-x86_64.AppImage" --appimage-extract > /dev/null)
}

at_commit() {   # REPO COMMIT DIR: x86sim's REPO at COMMIT in DIR
    [ -d "$3/.git" ] || { git init -q "$3"; git -C "$3" remote add origin "https://github.com/x86sim/$1.git"; }
    [ "$(git -C "$3" rev-parse -q --verify HEAD || true)" = "$2" ] && return
    git -C "$3" fetch -q --depth 1 origin "$2"
    git -C "$3" checkout -q -f "$2"
}

step_src() {
    mkdir -p "$V/src/boost"
    [ -d "$SRC/.git" ] || git clone -q --depth 1 -b "v$VER" https://github.com/x86sim/x86sim.git "$SRC"
    # the patches may come from a Windows checkout: git apply wants the line endings of the source
    local n p
    for n in $PATCHES; do
        p=$V/src/$n.diff
        tr -d '\r' < "$HERE/patches/x86sim/$n.diff" > "$p"
        if git -C "$SRC" apply --check "$p" 2>/dev/null; then git -C "$SRC" apply "$p"
        elif git -C "$SRC" apply --check -R "$p" 2>/dev/null; then say "$n.diff already applied"
        else say "$n.diff does not apply to $(git -C "$SRC" log -1 --format=%h)"; exit 1; fi
    done
    at_commit dynarmic $DYNARMIC "$DYN"
    git -C "$DYN" submodule update -q --init --depth 1
    at_commit metal2vulkan $M2V "$SRC/external/metal2vulkan"
    if [ ! -f "$V/src/boost/usr/include/boost/version.hpp" ]; then
        local dev
        dev=$(apt-cache depends libboost-dev | awk '/Depends:/{print $2; exit}')
        (cd "$V/src/boost" && apt-get download -q "$dev" && dpkg-deb -x "$dev"_*.deb .)
    fi
    say "x86sim $(git -C "$SRC" log -1 --format=%h), dynarmic $(git -C "$DYN" log -1 --format=%h)"
}

step_build() {
    cmake -S "$SRC/linux/arm64jit" -B "$V/build/jit" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DDYNARMIC_SRC="$DYN" \
        -DBoost_INCLUDE_DIR="$V/src/boost/usr/include" -DCMAKE_CXX_FLAGS="-isystem $V/src/boost/usr/include"
    ninja -C "$V/build/jit" -j"${JOBS:-10}" arm64jit
    (cd "$SRC/linux/mtlvk" && ${CARGO:-cargo} build --release --locked -j"${JOBS:-10}" --target-dir "$V/build/mtlvk")
}

step_mesa() {
    local M=$V/mesa
    [ -d "$M/.git" ] || git clone -q --depth 1 -b x86sim https://github.com/x86sim/mesa.git "$M"
    [ -f "$M/build/build.ninja" ] || meson setup "$M/build" "$M" --prefix="$M/install" --buildtype=release \
        -Dvulkan-drivers=microsoft-experimental -Dgallium-drivers= -Dplatforms= -Dopengl=false -Dgles1=disabled \
        -Dgles2=disabled -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dllvm=disabled -Dmicrosoft-clc=disabled \
        -Dvalgrind=disabled -Dlibunwind=disabled -Dvulkan-layers= -Dtools= -Dbuild-tests=false
    ninja -C "$M/build" -j"${JOBS:-10}" install
}

step_root() {
    mkdir -p "$V/data/runtimes" "$V/cache"
    local rt name c
    for rt in "$RTS"/ios-*-arm64; do
        name=$(basename "$rt")
        [ -d "$rt/RuntimeRoot" ] && [ ! -d "$V/data/runtimes/$name" ] || continue
        say "copying $name (Apple's files stay on this machine)"
        # a copy, never a link: a launcher writes into its runtime (each phone's LaunchAngels folder, iOS 26's dyld cache)
        mkdir "$V/data/runtimes/$name.part"
        tar -C "$rt" --exclude=./bundle --exclude='.x86sim-*' -cf - . | tar -C "$V/data/runtimes/$name.part" -xf -
        # iOS 26.x ships no dyld cache: x86sim 0.20 builds its own at the first phone (about a minute, 9 GB of memory)
        c=$V/data/runtimes/$name.part/RuntimeRoot/System/Library/Caches/com.apple.dyld
        case $name in ios-26.*) rm -f "$c"/dyld_sim_shared_cache_arm64* ;; esac
        mv "$V/data/runtimes/$name.part" "$V/data/runtimes/$name"
    done
    cat > "$V/data/x86sim.env" <<EOF
# x020 (orchard scripts/x86sim-v020.sh): phones render through x86Sim's Dozen (x86sim/mesa, branch x86sim). This Dozen is
# built without a window system, so it has no VK_KHR_surface, which mtlvk asks for: x86Sim's own lavapipe, named after it,
# brings it. Without it mtlvk does not start and a phone set to the GPU by name falls back to software rendering.
# Environment variables of the same name override this file.
export VK_ADD_DRIVER_FILES=$V/mesa/install/share/vulkan/icd.d/dzn_icd.x86_64.json:$APP/linux/mtlvk/target/lavapipe/x86sim_lvp_icd.json
export LD_LIBRARY_PATH=/usr/lib/wsl/lib
export dzn_enable_8bit_loads_stores=true
EOF
    # A dev home of its own too: each x86sim writes its tool wrappers there on every build, with its own path in them, so
    # two versions building at once would run each other's. The Swift toolchain is the installed one, by link.
    local dev=$HOME/.local/share/x86sim-dev t
    mkdir -p "$V/dev"
    for t in toolchains swift-lldb; do [ ! -d "$dev/$t" ] || ln -sfn "$dev/$t" "$V/dev/$t"; done
    [ ! -L "$dev/swift" ] || ln -sfn "$(readlink "$dev/swift")" "$V/dev/swift"
    cat > "$X020" <<EOF
#!/bin/bash
# x020: x86Sim v$VER on a data root of its own (orchard scripts/x86sim-v020.sh).
export X86SIM_DATA=$V/data X86SIM_CACHE=$V/cache X86SIM_DEV_HOME=$V/dev
exec $V/squashfs-root/AppRun "\$@"
EOF
    chmod +x "$X020"
    "$X020" --version
}

step_install() {
    [ -d "$APP" ] || { say "no $APP: run the root step first"; exit 1; }
    if pgrep -f "^darlingserver $V/cache/a64prefix-" > /dev/null; then
        say "a phone of $X020 is running: stop it first ($X020 stop NAME)"; exit 1
    fi
    local new to
    for to in darling/libexec/darling/usr/libexec/darling/libarm64jit.so linux/mtlvk/target/release/mtlvk; do
        new=$V/build/mtlvk/release/mtlvk
        [ "${to##*/}" = mtlvk ] || new=$V/build/jit/libarm64jit.so
        [ -f "$APP/$to.release" ] || cp -a "$APP/$to" "$APP/$to.release"
        cp "$new" "$APP/$to.new" && strip --strip-debug "$APP/$to.new" && mv -f "$APP/$to.new" "$APP/$to"
    done
    say "installed libarm64jit and mtlvk in $APP (the images need the aot step)"
}

capped() {   # COMMAND...: on AOT_CPUS processors, with at most MEM of memory (page cache included) where systemd can do it
    local cpus=${AOT_CPUS:-3} all
    all=$(nproc)
    set -- taskset -c "0-$(( (cpus < all ? cpus : all) - 1 ))" nice -n 10 "$@"
    if [ "$(ps -p 1 -o comm=)" = systemd ] && [ "$(id -u)" = 0 ]; then
        systemd-run --scope --quiet -p MemoryHigh="${MEM:-6G}" -p MemorySwapMax=2G "$@"
    else "$@"; fi
}

step_aot() {
    local os p
    for os in 27 26; do
        ls -d "$V/data/runtimes/ios-$os."* > /dev/null 2>&1 || continue
        p=orchard-iphone16pro-$os
        [ -d "$V/data/var/device-a64-$p" ] || "$X020" device create --model "iPhone 16 Pro" \
            --ios "$(basename "$(ls -d "$V/data/runtimes/ios-$os."* | sort -V | tail -1)" | cut -d- -f2)" "$p"
        # x86sim starts a translator per processor it may use; on all 20 the build left a 31 GB PC with 0.4 GB
        # free, on 6 it took 5 GB
        capped "$X020" aot --device "$p" update
    done
}

step_default() {
    mkdir -p "$DEPLOY"
    if [ -f "$DEPLOY/x86sim" ] && ! grep -q "x86sim-v020" "$DEPLOY/x86sim"; then
        cp -p "$DEPLOY/x86sim" "$DEPLOY/x86sim.before-v020"
    fi
    cat > "$DEPLOY/x86sim.new" <<EOF
#!/bin/bash
# The x86sim orchard uses: v$VER (scripts/x86sim-v020.sh default; its rollback puts x86sim.before-v020 back).
export X86SIM_DATA=$V/data X86SIM_CACHE=$V/cache X86SIM_DEV_HOME=$V/dev
exec $V/squashfs-root/AppRun "\$@"
EOF
    chmod +x "$DEPLOY/x86sim.new" && mv -f "$DEPLOY/x86sim.new" "$DEPLOY/x86sim"
    say "$DEPLOY/x86sim now runs $VER; x26 and x27 still run 0.11.0 with their own phones"
}

step_rollback() {
    [ -f "$DEPLOY/x86sim.before-v020" ] || { say "nothing to put back in $DEPLOY"; exit 1; }
    mv -f "$DEPLOY/x86sim.before-v020" "$DEPLOY/x86sim"
    say "$DEPLOY/x86sim is the one from before; $V is untouched"
}

steps=("$@")
[ ${#steps[@]} -gt 0 ] || steps=(all)
for s in "${steps[@]}"; do
    case $s in
        all) step_fetch; step_src; step_build; step_mesa; step_root; step_install; step_aot ;;
        fetch|src|build|mesa|root|install|aot|default|rollback) "step_$s" ;;
        *) echo "unknown step $s (all, fetch, src, build, mesa, root, install, aot, default, rollback)"; exit 2 ;;
    esac
done
