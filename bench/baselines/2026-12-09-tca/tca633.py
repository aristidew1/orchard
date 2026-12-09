"""Item 7: does TCA Todos resolve and build for iOS 26.5 when `swift` (package resolution: dump-package, dump-pif,
resolve) is Swift 6.3.3, Xcode 26.6's version, instead of x86sim's 6.4.2? Same environment and argv as orchard's
backend for the iOS 26 run, plus a PATH dir whose `swift` runs /opt/swift-6.3.3 (libxml2.so.2 from /opt/libxml2/lib)."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from orchard.backends import DeviceSpec
from orchard.backends.x86sim import X86simBackend

work = Path(sys.argv[1])            # a copy of the TCA checkout
arm = sys.argv[2]                   # "633" or "own"
b = X86simBackend(["/root/x86sim/ios26/x26"])
b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
env = {**os.environ, **b._build_env()}
if arm == "633":
    shim = Path("/root/work/swift633-shim")
    shim.mkdir(exist_ok=True)
    for tool in ("swift", "swift-package", "swift-build"):
        f = shim / tool
        # SwiftPM 6.3's dump-pif needs --build-system swiftbuild (6.4's default): "PIF generation is not applicable to
        # the native build system"
        f.write_text('#!/bin/sh\nexport LD_LIBRARY_PATH=/opt/libxml2/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}\n'
                     f'T=/opt/swift-6.3.3/usr/bin/{tool}\n'
                     'case " $* " in *" dump-pif "*) case " $* " in *" --build-system "*) ;; *)\n'
                     '  if [ "$1" = package ]; then shift; exec "$T" package --build-system swiftbuild "$@"; fi\n'
                     '  exec "$T" --build-system swiftbuild "$@";; esac;; esac\n'
                     'exec "$T" "$@"\n')
        f.chmod(0o755)
    # Swift Build finds its toolchain from the `swift` on its PATH: x86sim's own for swbuild and what it runs
    real = Path.home() / ".local/share/omarchy-apple-dev/swiftbuild/current/libexec/sweetpad/swbuild"
    swb = Path("/root/work/swift633-swbuild")
    swb.write_text('#!/bin/sh\nPATH=$(printf %s "$PATH" | tr : "\\n" | grep -vx ' + str(shim) + ' | paste -sd: -)\n'
                   f'export PATH\nexec "{real}" "$@"\n')
    swb.chmod(0o755)
    env["X86SIM_SWBUILD_REAL"] = str(swb)
    env["PATH"] = f"{shim}:{env['PATH']}"
dd = work / "build/DerivedData"
argv = b.cmd + ["tool", "xcodebuild", "-workspace", "ComposableArchitecture.xcworkspace", "-scheme", "Todos",
                "-configuration", "Debug", "-destination", "generic/platform=iOS Simulator", "-derivedDataPath", str(dd),
                "build"] + b._swift_settings()
print("argv:", " ".join(argv), flush=True)
print("swift on PATH:", subprocess.run(["sh", "-c", "command -v swift; swift --version 2>&1 | head -1"], env=env,
                                       capture_output=True, text=True).stdout.strip(), flush=True)
t = time.time()
r = subprocess.run(argv, cwd=work, env=env, capture_output=True, text=True)
out = r.stdout + r.stderr
(work.parent / f"tca633-{arm}.log").write_text(out)
print(f"exit {r.returncode} in {time.time() - t:.0f}s", flush=True)
print("\n".join(l for l in out.splitlines() if "error" in l.lower())[:3000])
print(out[-1500:])
