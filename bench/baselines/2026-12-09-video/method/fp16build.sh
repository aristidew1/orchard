#!/bin/bash
# fp16build.sh: fp16.cpp on fp16conv.h in the two translator trees deployed since 2026-12-08 (src26: iOS 26.5's
# Darling tree, src27: the installed one), the conversion test, both builds, and orchard's patch against x86sim 0387084b.
set -e
S=/mnt/c/Users/arist/AppData/Local/Temp/claude/49beaf7c29eb013d/45a5563c-5a04-402c-aebb-385665f7035a/scratchpad
T=/root/work/translator
W=/root/work/fp16
mkdir -p $W/stage $W/base/linux/arm64jit $W/new/linux/arm64jit
for f in fp16conv.h fp16conv_test.cpp fp16apply.py; do tr -d '\r' < $S/$f > $W/stage/$f; done
# the patch: x86sim 0387084b's fp16.cpp (= src26's = src27's) before and after
cmp -s /root/audit/x86sim/linux/arm64jit/fp16.cpp $T/src26/linux/arm64jit/fp16.cpp
cmp -s /root/audit/x86sim/linux/arm64jit/fp16.cpp $T/src27/linux/arm64jit/fp16.cpp
cp /root/audit/x86sim/linux/arm64jit/fp16.cpp $W/base/linux/arm64jit/
cp /root/audit/x86sim/linux/arm64jit/fp16.cpp $W/new/linux/arm64jit/
python3 $W/stage/fp16apply.py $W/new/linux/arm64jit
(cd $W && diff -Naur base new | sed -e 's#^--- base/#--- a/#' -e 's#^+++ new/#+++ b/#' > fp16-convert.diff) || true
# the test, from the new tree
cd $W && /usr/local/bin/clang++ -O2 -std=c++17 -pthread new/linux/arm64jit/fp16conv_test.cpp -o fp16conv_test2 && nice ./fp16conv_test2 | tail -n 2
for v in 26 27; do
  D=$T/src$v/linux/arm64jit
  [ -f $D/fp16.cpp.pre-fp16conv ] || cp $D/fp16.cpp $D/fp16.cpp.pre-fp16conv
  cp $W/new/linux/arm64jit/fp16.cpp $W/new/linux/arm64jit/fp16conv.h $W/new/linux/arm64jit/fp16conv_test.cpp $D/
  nice ninja -C $T/build$v -j10 arm64jit > $W/build$v.log 2>&1 || { tail -n 20 $W/build$v.log; exit 1; }
  cp $T/build$v/libarm64jit.so $W/libarm64jit.fp16.$v.so
  echo "build$v: $(md5sum < $W/libarm64jit.fp16.$v.so | cut -c1-8) soft-fp calls left in fp16_interpret: $(objdump -d --no-show-raw-insn $W/libarm64jit.fp16.$v.so | awk '/<_ZN3a6414fp16_interpret/,/^$/' | grep -c '__extendhfsf2\|__truncsfhf2\|__truncdfhf2')"
done
wc -l $W/fp16-convert.diff
echo EXIT=0
