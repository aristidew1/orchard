#!/usr/bin/env python3
"""composition.py MANIFEST [LABEL]...: what an AOT image holds (x86sim-aot's aot/manifest.json): system and app chunks in
the image, apps never run (no profile hits), and the state of the libraries every UIKit / SwiftUI app runs."""
import json
import sys

KEYS = ["UIKitCore", "SwiftUI", "SwiftUICore", "Foundation", "CoreFoundation", "libswiftCore.dylib", "QuartzCore",
        "CoreText", "CoreGraphics", "libobjc.A.dylib", "libdispatch.dylib", "BaseBoard", "FrontBoardServices",
        "RenderBox", "AnimationKit"]


def mb(lst):
    return round(sum(v.get("bytes", 0) for _, v in lst) / 2**20)


for path in sys.argv[1:]:
    m = json.load(open(path))
    c = m["chunks"]
    img = m.get("image") or {}
    inimg = [(k, v) for k, v in c.items() if v.get("state") in ("built", "truncated")]
    apps = [(k, v) for k, v in inimg if k.startswith("Containers/")]
    libs = [(k, v) for k, v in inimg if not k.startswith("Containers/")]
    cold = [(k, v) for k, v in apps if not v.get("hot")]
    ev = sum(1 for v in c.values() if v.get("state") == "evicted")
    print(f"{path.rsplit('/', 1)[-1]}: image {img.get('blocks')} blocks, {round((img.get('code_size') or 0) / 2**20)} MB code; "
          f"in it {len(libs)} system chunks ({mb(libs)} MB), {len(apps)} app chunks ({mb(apps)} MB; never run: {len(cold)}, "
          f"{mb(cold)} MB); evicted records {ev}")
    st = {k.rsplit("/", 1)[-1]: v.get("state") for k, v in c.items() if not k.startswith("Containers/")}
    print("   " + ", ".join(f"{n} {st.get(n)}" for n in KEYS))
