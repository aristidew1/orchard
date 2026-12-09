"""fp16apply.py ARM64JIT_DIR: switch fp16.cpp to the integer conversions of fp16conv.h (copied there with its test)."""
import re
import shutil
import sys
from pathlib import Path

d = Path(sys.argv[1])
here = Path(__file__).resolve().parent
src = (d / "fp16.cpp").read_text()
orig = src
src = src.replace('#include <cstring>\n', '#include <cstring>\n#include "fp16conv.h"\n', 1)
src = src.replace(
    "inline float h2f(uint16_t h) { _Float16 f; memcpy(&f, &h, 2); return (float)f; }\n"
    "inline uint16_t f2h(float x) { _Float16 f = (_Float16)x; uint16_t h; memcpy(&h, &f, 2); return h; }\n",
    "using fp16conv::h2f;  // exact (integer arithmetic, fp16conv.h)\n"
    "using fp16conv::f2h;  // round to nearest even\n", 1)
src = src.replace(
    "    const _Float16 f = (_Float16)x;\n    uint16_t h; memcpy(&h, &f, 2);\n",
    "    const uint16_t h = fp16conv::d2h_rn(x);\n", 1)
src = src.replace("    const double back = (double)f;\n", "    const double back = (double)h2f(h);\n", 1)
src = src.replace("(double)(_Float16)r == r", "(double)h2f(fp16conv::d2h_rn(r)) == r", 1)
left = [l for l in src.splitlines() if "_Float16" in l and not l.lstrip().startswith("//")]
if left or src == orig or src.count("fp16conv::") != 4:
    sys.exit(f"fp16apply: unexpected fp16.cpp (left: {left})")
(d / "fp16.cpp").write_text(src)
for f in ("fp16conv.h", "fp16conv_test.cpp"):
    shutil.copy(here / f, d / f)
print("fp16apply: fp16.cpp switched to fp16conv.h in", d)
