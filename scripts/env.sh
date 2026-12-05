# Shell environment for orchard inside WSL / Linux. Source it: `. scripts/env.sh`
# Paths are overridable; defaults match `scripts/install.sh`.
export ORCHARD_PREFIX=${ORCHARD_PREFIX:-/opt/orchard}
export ORCHARD_HOME=${ORCHARD_HOME:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
export ISIM_SWIFT_TOOLCHAIN=${ISIM_SWIFT_TOOLCHAIN:-/opt/swift-6.2.4}
export PATH=$ORCHARD_PREFIX/bin:$ORCHARD_PREFIX/venv/bin:/usr/lib/llvm-22/bin:$ISIM_SWIFT_TOOLCHAIN/usr/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LD_LIBRARY_PATH=${ORCHARD_LIBXML2:-/opt/libxml2/lib}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
export PYTHONPATH=$ORCHARD_HOME${PYTHONPATH:+:$PYTHONPATH}
