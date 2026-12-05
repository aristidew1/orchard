# Shell environment for orchard inside WSL / Linux. Source it: `. scripts/env.sh`
# Paths are overridable; defaults match `scripts/install.sh`.
export ORCHARD_PREFIX=${ORCHARD_PREFIX:-/opt/orchard}
export ORCHARD_HOME=${ORCHARD_HOME:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
export ISIM_SWIFT_TOOLCHAIN=${ISIM_SWIFT_TOOLCHAIN:-/opt/swift-6.2.4}
# scripts/ first: the `ios` launcher and the `xcodegen` wrapper (which needs an older libxml2 on some distributions;
# it is set for xcodegen only, never globally: isim's XMLParser loads the host's libxml2 and must get the system one).
export PATH=$ORCHARD_HOME/scripts:$ORCHARD_PREFIX/bin:$ORCHARD_PREFIX/venv/bin:/usr/lib/llvm-22/bin:$ISIM_SWIFT_TOOLCHAIN/usr/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PYTHONPATH=$ORCHARD_HOME${PYTHONPATH:+:$PYTHONPATH}
