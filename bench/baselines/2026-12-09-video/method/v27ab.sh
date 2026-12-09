#!/bin/bash
# v27ab.sh: iOS 27.2 (installed translator): BGRA pass before and after fp16-convert (swap by rename, backup .pre-fp16)
D=/root/.local/share/x86sim/app/0.11.0/darling/libexec/darling/usr/libexec/darling
OSV=27 bash /root/work/vfp16c.sh before27
[ -f $D/libarm64jit.so.pre-fp16 ] || cp -a $D/libarm64jit.so $D/libarm64jit.so.pre-fp16
cp /root/work/fp16/libarm64jit.fp16.27.so $D/.libarm64jit.so.new && mv -f $D/.libarm64jit.so.new $D/libarm64jit.so
OSV=27 bash /root/work/vfp16c.sh after27
for f in sums-1 sums-2; do diff -q /root/work/vfp16/before27/$f.txt /root/work/vfp16/after27/$f.txt >/dev/null && echo "$f: same checksums before/after" || echo "$f: CHECKSUMS DIFFER"; done
echo ALLDONE
