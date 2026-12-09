#!/bin/bash
# dynsync.sh: the tested dynarmic (/root/work/dynfp16/dynarmic: x86sim 0387084b's + dynfp16patch.py) into src26 / src27
# (only the files the patch changes; then each tree must equal it), rebuild build26 / build27, copy the results to
# /root/work/dynfp16/libarm64jit.dynfp16.{26,27}.so and write the orchard diff (base: x86sim 0387084b's dynarmic).
set -e
W=/root/work/dynfp16
T=/root/work/translator
P=/root/audit/x86sim
cd $W
FILES=$(diff -rq $P/external/dynarmic $W/dynarmic | sed -n 's#^Files .* and '$W'/dynarmic/\(.*\) differ$#\1#p')
echo "$FILES" | wc -l
for t in 26 27; do
  D=$T/src$t/external/dynarmic
  for f in $FILES; do cp $W/dynarmic/$f $D/$f; done
  diff -r $W/dynarmic $D > /dev/null || { echo "src$t differs from the tested tree"; exit 1; }
  cmp $T/src$t/linux/arm64jit/jitcache.cpp $P/linux/arm64jit/jitcache.cpp
  nice ninja -C $T/build$t -j12 arm64jit > $W/build$t.log 2>&1 || { grep -n "error" $W/build$t.log | head -30; echo BUILD_FAILED; exit 1; }
  grep -c "emit_x64_vector_floating_point" $W/build$t.log
  cp $T/build$t/libarm64jit.so $W/libarm64jit.dynfp16.$t.so
  md5sum $W/libarm64jit.dynfp16.$t.so
done
rm -rf diffbase diffnew chk && mkdir -p diffbase/external diffnew/external
cp -a $P/external/dynarmic diffbase/external/ && cp -a $W/dynarmic diffnew/external/
(diff -Naur diffbase diffnew || true) | sed -e 's#^--- diffbase/#--- a/#' -e 's#^+++ diffnew/#+++ b/#' > $W/fp16-dynarmic.diff
grep "^+++ " $W/fp16-dynarmic.diff | cut -f1
wc -l $W/fp16-dynarmic.diff
mkdir -p chk/external && cp -a $P/external/dynarmic chk/external/
(cd chk && patch -p1 < $W/fp16-dynarmic.diff > /dev/null && diff -r external/dynarmic $W/dynarmic > /dev/null && echo APPLIES_TO_0387084b_AND_GIVES_THE_TESTED_TREE)
echo EXIT=0
