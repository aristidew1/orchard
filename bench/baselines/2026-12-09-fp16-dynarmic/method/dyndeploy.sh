#!/bin/bash
# dyndeploy.sh OSV: install /root/work/dynfp16/libarm64jit.dynfp16.$OSV.so as that system's translator (by a rename, so
# running processes keep theirs; the previous one kept as .pre-dynfp16), then run vfp16c.sh dyn$OSV.
set -e
OSV=$1
if [ $OSV = 26 ]; then JIT=/root/x86sim/ios26/dar/darling-userns/libexec/darling/usr/libexec/darling/libarm64jit.so
else JIT=/root/.local/share/x86sim/app/0.11.0/darling/libexec/darling/usr/libexec/darling/libarm64jit.so; fi
NEW=/root/work/dynfp16/libarm64jit.dynfp16.$OSV.so
if ! cmp -s $NEW $JIT; then
  [ -f $JIT.pre-dynfp16 ] || cp -p $JIT $JIT.pre-dynfp16
  cp $NEW $JIT.new && mv $JIT.new $JIT
fi
md5sum $JIT $JIT.pre-dynfp16
OSV=$OSV bash /root/work/vfp16c.sh dyn$OSV
