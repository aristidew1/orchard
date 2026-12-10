#!/usr/bin/env bash
# Build and deploy one x86sim launcher with orchard's x86sim source patches (patches/x86sim, in the order of
# patches/README.md), for builds (`x86sim tool xcodebuild`) and phones alike:
#
#   1. $DEPLOY/src: x86sim at 0387084b (cloned from $X86SIM_SRC), the patches applied in order; any that does not apply
#      stops the script;
#   2. $DEPLOY/target: the launcher built there (cargo, offline when the registry is cached);
#   3. $DEPLOY/bin/x86sim: the launcher installed by a rename, so running phones keep the binary they started with;
#   4. $DEPLOY/x86sim: a wrapper, the command orchard's x86sim backend prefers when it exists (ORCHARD_X86SIM wins);
#   5. with X86SIM_DEPLOY_ROOT (a private x86sim data root, e.g. the iOS 26.5 one of docs/x86sim.md): its
#      tools/launcher/target/release/x86sim made a link to $DEPLOY/bin/x86sim. That path is the one x86sim's own
#      wrappers run (the App Intents tool lines, xcode-select, ...): without it they run the installed, unpatched
#      launcher. Every other entry stays a relative link into the installed data dir, which is never written.
#
#   scripts/x86sim-deploy.sh [all | src | build | install | root]     (default: all)
#
# Environment: X86SIM_DEPLOY (~/x86sim/deploy), X86SIM_SRC (a git checkout or URL of x86sim, default
# https://github.com/x86sim/x86sim), X86SIM_DEPLOY_ROOT (unset: no data root is touched), X86SIM_DATA
# (~/.local/share/x86sim, the installed data dir), CARGO (cargo). Licences: x86sim and the patches are GPL-3.0-or-later.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
DEPLOY=${X86SIM_DEPLOY:-$HOME/x86sim/deploy}
SRC_URL=${X86SIM_SRC:-https://github.com/x86sim/x86sim}
DATA=${X86SIM_DATA:-$HOME/.local/share/x86sim}
BASE=0387084b
# The order they apply in (patches/README.md): runtime and translator first, then the launcher's build tools, then
# the wait for a GPU helper still starting, the host directories a Linux build's debug map names, the browser
# viewer's stream (x86sim serve: full-size H.264 from NVENC, High / 60 fps by default on 127.0.0.1), and app chunks
# that compete with the system libraries for the AOT image by heat
PATCHES=(ios26-patches ios26-fidelity ios26-touch ios26-aot swiftbuild-patches standin-package-errors appintents-xcode
         gpu-start-wait host-paths serve-quality aot-app-heat)
say() { echo "[x86sim-deploy] $*"; }
rel() { python3 -I -c 'import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' "$1" "$2"; }

step_src() {
    mkdir -p "$DEPLOY"
    [ -d "$DEPLOY/src/.git" ] || git clone -q --no-checkout "$SRC_URL" "$DEPLOY/src"
    git -C "$DEPLOY/src" checkout -q -f "$BASE"
    git -C "$DEPLOY/src" clean -fdq
    for p in "${PATCHES[@]}"; do
        git -C "$DEPLOY/src" apply --check "$here/patches/x86sim/$p.diff" || { say "$p.diff does not apply on $BASE + the ones before it"; exit 1; }
        git -C "$DEPLOY/src" apply "$here/patches/x86sim/$p.diff"
        say "applied $p.diff"
    done
}

step_build() {
    (cd "$DEPLOY/src/tools/launcher" && ${CARGO:-cargo} build --release --offline --target-dir "$DEPLOY/target") \
        || (cd "$DEPLOY/src/tools/launcher" && ${CARGO:-cargo} build --release --target-dir "$DEPLOY/target")
}

step_install() {
    mkdir -p "$DEPLOY/bin"
    cp "$DEPLOY/target/release/x86sim" "$DEPLOY/bin/x86sim.new"
    mv -f "$DEPLOY/bin/x86sim.new" "$DEPLOY/bin/x86sim"
    local root=${X86SIM_DEPLOY_ROOT:-}
    cat > "$DEPLOY/x86sim.new" <<EOF
#!/bin/bash
# x86sim with orchard's patches (scripts/x86sim-deploy.sh: ${PATCHES[*]}), the installed Darling tree and translator.
${root:+export X86SIM_ROOT=$root}
export PATH=$DATA/app/0.11.0/bin:\$PATH
exec $DEPLOY/bin/x86sim "\$@"
EOF
    chmod +x "$DEPLOY/x86sim.new"
    mv -f "$DEPLOY/x86sim.new" "$DEPLOY/x86sim"
    say "installed $DEPLOY/bin/x86sim and the wrapper $DEPLOY/x86sim"
}

# The data root's tools: a directory of relative links to the installed tools, but for the launcher binary
step_root() {
    local R=${X86SIM_DEPLOY_ROOT:-}
    [ -n "$R" ] || { say "X86SIM_DEPLOY_ROOT unset: no data root linked"; return 0; }
    [ -d "$R" ] || { say "no data root at $R"; exit 1; }
    local TS T rd
    TS=$(readlink -f "$DATA/tools")
    T="$R/.tools-deploy"
    if [ ! -d "$T" ]; then
        rm -rf "$T.tmp"
        mkdir -p "$T.tmp/launcher/target/release"
        for e in "$TS"/*; do [ "$(basename "$e")" = launcher ] || ln -sfn "$(rel "$e" "$T")" "$T.tmp/$(basename "$e")"; done
        for d in launcher launcher/target launcher/target/release; do
            for e in "$TS/$d"/*; do
                case "$d/$(basename "$e")" in launcher/target|launcher/target/release|launcher/target/release/x86sim) continue ;; esac
                ln -sfn "$(rel "$e" "$T/$d")" "$T.tmp/$d/$(basename "$e")"
            done
        done
        mv "$T.tmp" "$T"
    fi
    rd="$T/launcher/target/release"
    ln -sfn "$(rel "$DEPLOY/bin/x86sim" "$rd")" "$rd/x86sim.new" && mv -Tf "$rd/x86sim.new" "$rd/x86sim"
    ln -sfn .tools-deploy "$R/tools.new" && mv -Tf "$R/tools.new" "$R/tools"
    say "$R/tools/launcher/target/release/x86sim -> $(readlink -f "$R/tools/launcher/target/release/x86sim")"
}

steps=("$@")
[ ${#steps[@]} -gt 0 ] || steps=(all)
for s in "${steps[@]}"; do
    case $s in
        all) step_src; step_build; step_install; step_root ;;
        src|build|install|root) "step_$s" ;;
        *) echo "unknown step $s (all, src, build, install, root)"; exit 2 ;;
    esac
done
