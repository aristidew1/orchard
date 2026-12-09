#!/bin/bash
# fp16jit.sh [threads] [quick]: build fp16jit_test against the patched dynarmic (/root/work/dynfp16/build) and run it.
# The reference lanes come from fp16.cpp as deployed (src26: x86sim 0387084b + fp16-convert.diff).
set -e
S=${FP16_SRC:-$(cd "$(dirname "$0")" && pwd)}  # the folder with fp16jit_test.cpp / dynfp16patch.py
W=/root/work/dynfp16
D=$W/dynarmic
B=$W/build/dynarmic
A=/root/work/translator/src26/linux/arm64jit
mkdir -p $W/t
tr -d '\r' < $S/fp16jit_test.cpp > $W/t/fp16jit_test.cpp
awk '/^namespace \{$/ {p=1} /^int fpcr_mode\(GuestThread/ {exit} p {print}' $A/fp16.cpp > $W/t/fp16ref.inc
cp $A/fp16conv.h $W/t/
# the encodings the test uses, as llvm-mc reads them
for e in 4e411402 4ec11402 6e411c02 4e413402 4ec13402 6ef9b802 4ef9b802 6e79d802 4e79d802 4e410c02 4ec10c02 4f011002 4f019002 \
         6e411c03 4e421463 4f311003 4e443463 4ec53463 6ef9b866 6e79d8c7 4ec314e8 4e411421 6e411c00 4e413401 4e400c00 4e410c01 6ef9b800 6e79d821; do
  printf "%s: " $e
  echo "0x${e:6:2} 0x${e:4:2} 0x${e:2:2} 0x${e:0:2}" | llvm-mc --disassemble -triple=arm64 -mattr=+fullfp16 2>&1 | grep -v "^\s*\.text" | tr -s " \t" " "
done
cd $W/t
/usr/local/bin/clang++ -O2 -std=c++20 -pthread -flto=thin -fuse-ld=lld -I. -I$D/src -I$D/externals/mcl/include -I$B/src \
  fp16jit_test.cpp $B/src/dynarmic/libdynarmic.a $B/externals/mcl/src/libmcl.a $B/externals/fmt/libfmt.a \
  $B/externals/zydis/libZydis.a $B/externals/zydis/zycore/libZycore.a -o fp16jit_test 2>&1 | grep -v "warning:" | head -40
ls -la fp16jit_test
nice ./fp16jit_test ${1:-8} $2
