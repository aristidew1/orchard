#!/bin/bash
# dynbuild.sh: x86sim's dynarmic (x86sim 0387084b, = src26's = src27's) with dynfp16patch.py in /root/work/dynfp16/dynarmic,
# and libarm64jit built on it in /root/work/dynfp16/build (src26's other sources); the deployed trees are not touched.
set -e
S=${FP16_SRC:-$(cd "$(dirname "$0")" && pwd)}  # the folder with fp16jit_test.cpp / dynfp16patch.py
W=/root/work/dynfp16
T=/root/work/translator
tr -d '\r' < $S/dynfp16patch.py > $W/dynfp16patch.py
if [ "$1" = fresh ] || [ ! -d $W/dynarmic ]; then
  rm -rf $W/dynarmic
  cp -a /root/audit/x86sim/external/dynarmic $W/dynarmic
  python3 $W/dynfp16patch.py $W/dynarmic
fi
if [ ! -f $W/build/build.ninja ]; then
  cmake -S $T/src26/linux/arm64jit -B $W/build -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_COMPILER=/usr/local/bin/clang -DCMAKE_CXX_COMPILER=/usr/local/bin/clang++ \
    -DBoost_INCLUDE_DIR=/root/audit/boost/root/usr/include -DDYNARMIC_SRC=$W/dynarmic > $W/cmake.log 2>&1 || { tail -n 30 $W/cmake.log; exit 1; }
fi
nice ninja -C $W/build -j12 arm64jit > $W/build.log 2>&1 || { grep -n "error" $W/build.log | head -40; tail -n 20 $W/build.log; echo BUILD_FAILED; exit 1; }
ls -la $W/build/libarm64jit.so
find $W/build -name "*.a" | head -20
echo EXIT=0
