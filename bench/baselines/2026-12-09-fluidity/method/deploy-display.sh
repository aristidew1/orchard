#!/bin/bash
# deploy-display.sh: installs tonight's display-path builds for every phone that boots with the deployed data root
# (/root/x86sim/ios26/root: x26, x27, ~/x86sim/deploy/x86sim, the hub) at its next start; running phones keep theirs.
#  - simfb: host/simfb was a link to x86sim 0.11.0's (../../../../.local/share/x86sim/app/0.11.0/host/simfb); it becomes
#    a directory with this work's build (patches/x86sim/simfb-pacing.diff, with its defaults) for arm64 and links to the
#    installed tvOS / watchOS / visionOS builds.
#  - mtlvk: ~/x86sim/deploy/bin/mtlvk pointed at /root/work/gpu/x86sim/linux/mtlvk/target/release/mtlvk (gpu-patches +
#    gpu-speed); it points at a copy of this work's build (+ patches/x86sim/gpu-copyback.diff).
# Rollback: /root/x86sim/display-rollback-20261209.sh (written here).
set -e
H=/root/x86sim/ios26/root/host
W=/root/work/flnight
RB=/root/x86sim/display-rollback-20261209.sh
OLD_MTLVK=$(readlink /root/x86sim/deploy/bin/mtlvk)
OLD_SIMFB=$(readlink $H/simfb || true)
[ -n "$OLD_SIMFB" ] || { echo "host/simfb is not a link (already deployed?)"; exit 1; }
cat > $RB <<EOF
#!/bin/bash
# undo deploy-display.sh (2026-12-09)
rm -rf $H/simfb && ln -s $OLD_SIMFB $H/simfb
ln -sfn $OLD_MTLVK /root/x86sim/deploy/bin/mtlvk
EOF
chmod +x $RB
# simfb
T=$H/simfb.new
rm -rf $T
mkdir -p $T/arm64/SimFramebuffer.framework
for p in arm64-tvos arm64-watchos arm64-xros; do ln -s ../../../../../.local/share/x86sim/app/0.11.0/host/simfb/$p $T/$p; done
cp $W/simfb/SimFramebuffer.fl6 $T/arm64/SimFramebuffer.framework/SimFramebuffer
cp $W/simfb/simfb-fl6.c $T/simfb.c
rm $H/simfb && mv $T $H/simfb
# mtlvk
cp $W/x86sim/linux/mtlvk/target/release/mtlvk /root/x86sim/deploy/bin/mtlvk.fl-20261209.new
mv -f /root/x86sim/deploy/bin/mtlvk.fl-20261209.new /root/x86sim/deploy/bin/mtlvk.fl-20261209
ln -sfn /root/x86sim/deploy/bin/mtlvk.fl-20261209 /root/x86sim/deploy/bin/mtlvk
echo "simfb: $(md5sum $H/simfb/arm64/SimFramebuffer.framework/SimFramebuffer)"
echo "       (was $OLD_SIMFB: $(md5sum /root/.local/share/x86sim/app/0.11.0/host/simfb/arm64/SimFramebuffer.framework/SimFramebuffer | cut -d' ' -f1))"
ls -la $H/simfb $H/simfb/arm64/SimFramebuffer.framework
readlink -f $H/simfb/arm64-tvos
echo "mtlvk: $(readlink /root/x86sim/deploy/bin/mtlvk) $(md5sum /root/x86sim/deploy/bin/mtlvk | cut -d' ' -f1) (was $OLD_MTLVK $(md5sum $OLD_MTLVK | cut -d' ' -f1))"
echo "rollback: $RB"; cat $RB
