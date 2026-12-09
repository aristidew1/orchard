#!/bin/bash
# fl-boot.sh: (re)start this work's phone (fl-env.sh: OS, MODE, ROOT) with its own GPU helper (share_mtlvk off), wait
# for the home screen, print which device the helper renders on, the Dozen library it mapped, and the nice values.
# EXTRA_ENV: launcher.json extra_env (A64_ENV for launchd_sim).
. /root/work/flnight/fl-env.sh
if ! $X device list 2>/dev/null | grep -q " $P\$"; then
  ios=26.5; [ "$OS" = 27 ] && ios=27.2
  $X device create --model "iPhone 16 Pro" --ios $ios $P 2>&1 | tail -1
fi
gpu=auto; [ "$MODE" = cpu ] && gpu=cpu
cat > $DEVDIR/launcher.json <<EOF
{"metal":"all","mem_max":"","cpu_quota":"","cpu_weight":"","io_max":"","io_iops":"","jobs":"std","extra_env":"${EXTRA_ENV:-}","share_mtlvk":false,"gpu":"$gpu","scaling":"smooth"}
EOF
$X stop $P >/dev/null 2>&1
t0=$(date +%s)
echo "start $(date -Is) load $(cut -d' ' -f1-3 /proc/loadavg) OS=$OS MODE=$MODE ROOT=$ROOT x=$X icd=${VK_ADD_DRIVER_FILES:-none} mtlvk=${X86SIM_MTLVK:-default}"
$X start $P --wait 1800 2>&1 | tail -1
$X --phone $P wait home 1800 2>&1 | tail -1
echo "home after $(( $(date +%s) - t0 )) s"
$X --phone $P gpu 2>&1 | tail -1
for pid in $(pgrep -f "[m]tlvk .*run-a64-orchard-fl-$OS/mtlvk"); do
  echo "helper pid $pid ni $(ps -o ni= -p $pid): $(tr '\0' ' ' < /proc/$pid/cmdline | cut -c1-160)"
  grep -o "/[^ ]*libvulkan_[a-z]*\.so[^ ]*" /proc/$pid/maps | sort -u
done
head -3 $RUNDIR/mtlvk.log
ls -la /dev/shm/ | grep "fl-$OS" | head -3
sleep ${SETTLE:-15}
$X --phone $P status_bar override --time 9:41 --dataNetwork wifi --wifiBars 3 --cellularBars 4 --batteryState charged --batteryLevel 100 >/dev/null 2>&1
echo "boot done $(date -Is) load $(cut -d' ' -f1-3 /proc/loadavg)"
