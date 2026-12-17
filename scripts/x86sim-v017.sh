#!/usr/bin/env bash
# x86Sim v0.17.0 with orchard's upstreamed changes, on a data root of its own (x017), beside x27 (0.11.0 + patches):
#
#   1. fetch   the v0.17.0 AppImage (checked against the release's SHA256SUMS) and extract it into $V/squashfs-root;
#   2. src     x86sim's branch orchard/v0.17.0 (aristidew1/x86sim: v0.17.0 + the commits of x86sim#683-#691) and
#              dynarmic's orchard/v0.17.0-fp16 (aristidew1/dynarmic: 79dd6767, v0.17.0's pointer, + x86sim/dynarmic#13);
#   3. build   libarm64jit (CMake, on that dynarmic) and the launcher (cargo, release);
#   4. root    $V/data: a copy of the installed iOS 27.2 runtime (never a link: the launcher writes LaunchAngels folders
#              into its runtime, and `device prune` there would remove the other data root's), x86sim.env for the GPU
#              (x86Sim's Dozen, see step 5), the wrapper $X017;
#   5. mesa    Dozen from x86sim/mesa's x86sim branch with patches/mesa/dzn-x86sim-v017.patch into $V/mesa/install,
#              as the release's docs/REPOS.md builds it (orchard's /opt/mesa-dzn lacks what 0.17's metal2vulkan
#              needs: shaderInt8, 8-bit storage, and on a discrete GPU the patch's DEVICE_LOCAL | HOST_VISIBLE
#              buffer memory);
#   6. install the built launcher and libarm64jit into $V/data/app/0.17.0 (the release's kept as *.release). Run after
#              the first `x017 --version`, which copies the payload there.
#
#   scripts/x86sim-v017.sh [all | fetch | src | build | root | mesa | install]      (default: all)
#
# Nothing here writes ~/.local/share/x86sim or ~/.cache/x86sim. Environment: X86SIM_V017 (/root/x86sim/v017),
# X017 (/root/x86sim/x017), X86SIM_RUNTIME (the installed ios-27.2-24B8117-arm64), CARGO, RUSTUP_HOME / CARGO_HOME.
# Licences: x86sim and the changes are GPL-3.0-or-later; Mesa MIT.
set -euo pipefail
V=${X86SIM_V017:-/root/x86sim/v017}
X017=${X017:-/root/x86sim/x017}
VER=0.17.0
URL=https://github.com/x86sim/x86sim/releases/download/v$VER
RT=${X86SIM_RUNTIME:-$HOME/.local/share/x86sim/runtimes/ios-27.2-24B8117-arm64}
SRC=$V/src/x86sim
DYN=$V/src/dynarmic
say() { echo "[x86sim-v017] $*"; }

step_fetch() {
    mkdir -p "$V/dl"
    cd "$V/dl"
    [ -f "x86sim-$VER-x86_64.AppImage" ] || curl -sSfL -o "x86sim-$VER-x86_64.AppImage" "$URL/x86sim-$VER-x86_64.AppImage"
    curl -sSfL -o SHA256SUMS "$URL/SHA256SUMS"
    sha256sum -c --ignore-missing SHA256SUMS
    chmod +x "x86sim-$VER-x86_64.AppImage"
    [ -d "$V/squashfs-root" ] || (cd "$V" && "$V/dl/x86sim-$VER-x86_64.AppImage" --appimage-extract > /dev/null)
}

step_src() {
    mkdir -p "$V/src"
    [ -d "$SRC/.git" ] || git clone -q --no-checkout https://github.com/aristidew1/x86sim.git "$SRC"
    git -C "$SRC" fetch -q origin orchard/v0.17.0
    git -C "$SRC" checkout -q -f FETCH_HEAD
    [ -d "$DYN/.git" ] || git clone -q --no-checkout https://github.com/aristidew1/dynarmic.git "$DYN"
    git -C "$DYN" fetch -q origin orchard/v0.17.0-fp16
    git -C "$DYN" checkout -q -f FETCH_HEAD
    git -C "$DYN" submodule update -q --init --depth 50
    say "x86sim $(git -C "$SRC" log -1 --format=%h), dynarmic $(git -C "$DYN" log -1 --format=%h)"
}

step_build() {
    cmake -S "$SRC/linux/arm64jit" -B "$V/build/jit" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DDYNARMIC_SRC="$DYN" ${BOOST_INCLUDE:+-DBoost_INCLUDE_DIR=$BOOST_INCLUDE}
    ninja -C "$V/build/jit" arm64jit
    (cd "$SRC/tools/launcher" && ${CARGO:-cargo} build --release --target-dir "$V/build/launcher")
}

step_root() {
    mkdir -p "$V/data/runtimes" "$V/cache"
    [ -d "$V/data/runtimes/$(basename "$RT")" ] || cp -a "$RT" "$V/data/runtimes/"
    rm -rf "$V/data/runtimes/$(basename "$RT")"/RuntimeRoot/System/Library/LaunchAngels/.x86sim-device-*
    cat > "$V/data/x86sim.env" <<EOF
# x017: phones render through x86Sim's Dozen (scripts/x86sim-v017.sh mesa), CPU phones on 0.17's lavapipe.
export VK_ADD_DRIVER_FILES=$V/mesa/install/share/vulkan/icd.d/dzn_icd.x86_64.json:$V/data/app/$VER/linux/mtlvk/target/lavapipe/lvp_icd.json
export LD_LIBRARY_PATH=/usr/lib/wsl/lib
export dzn_enable_8bit_loads_stores=true
EOF
    cat > "$X017" <<EOF
#!/bin/bash
# x017: x86Sim v$VER with orchard's upstreamed changes (orchard scripts/x86sim-v017.sh), on a data root of its own.
export X86SIM_DATA=$V/data X86SIM_CACHE=$V/cache
exec $V/squashfs-root/AppRun "\$@"
EOF
    chmod +x "$X017"
    "$X017" --version
    say "pick the RTX for a phone: $X017 --phone NAME gpu set nvidia (auto takes the Intel iGPU, which corrupts glyphs)"
}

step_mesa() {
    local M=$V/mesa P
    P=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/patches/mesa/dzn-x86sim-v017.patch
    [ -d "$M/.git" ] || git clone -q --depth 1 -b x86sim https://github.com/x86sim/mesa.git "$M"
    # the patch was made on x86sim/mesa 7213c27 (2026-12-17): GPU upload heaps (the RTX reaches the floor), no
    # pipeline-state disk cache on NVIDIA (its WSL driver aborts in GetCachedBlob), Vulkan 1.3's generic layouts
    if git -C "$M" apply --check "$P" 2>/dev/null; then git -C "$M" apply "$P"
    elif git -C "$M" apply --check -R "$P" 2>/dev/null; then say "dzn-x86sim-v017.patch already applied"
    else say "dzn-x86sim-v017.patch does not apply to $(git -C "$M" log -1 --format=%h)"; exit 1; fi
    [ -f "$M/build/build.ninja" ] || meson setup "$M/build" "$M" --prefix="$M/install" --buildtype=release \
        -Dvulkan-drivers=microsoft-experimental -Dgallium-drivers= -Dplatforms= -Dopengl=false -Dgles1=disabled \
        -Dgles2=disabled -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dllvm=disabled -Dmicrosoft-clc=disabled \
        -Dvalgrind=disabled -Dlibunwind=disabled -Dvulkan-layers= -Dtools= -Dbuild-tests=false
    ninja -C "$M/build" install
}

step_install() {
    local A=$V/data/app/$VER
    [ -d "$A" ] || { say "no $A: run $X017 --version first"; exit 1; }
    local L=$A/tools/launcher/target/release/x86sim J=$A/darling/libexec/darling/usr/libexec/darling/libarm64jit.so
    [ -f "$L.release" ] || cp -a "$L" "$L.release"
    [ -f "$J.release" ] || cp -a "$J" "$J.release"
    cp "$V/build/launcher/release/x86sim" "$L.new" && mv -f "$L.new" "$L"
    cp "$V/build/jit/libarm64jit.so" "$J.new" && mv -f "$J.new" "$J"
    say "installed the launcher and libarm64jit in $A (phones pick them up at their next start)"
}

steps=("$@")
[ ${#steps[@]} -gt 0 ] || steps=(all)
for s in "${steps[@]}"; do
    case $s in
        all) step_fetch; step_src; step_build; step_mesa; step_root; step_install ;;
        fetch|src|build|root|mesa|install) "step_$s" ;;
        *) echo "unknown step $s (all, fetch, src, build, root, mesa, install)"; exit 2 ;;
    esac
done
