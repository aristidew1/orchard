#!/bin/bash
# fl-ab.sh RUN_ID "SIMFB_K=V ..." [REPEATS]: one A/B arm on this work's phone (fl-env.sh: OS, MODE, ROOT; default
# ROOT=private, this work's simfb): writes <device>/simfb.env, (re)boots the phone, keeps the simfb present trace
# (tracedump.py) while orchard's fluidity benchmark runs, then prints the summary and the trace per launch.
# PRIO=<nice>: renice the display-path processes (prio.sh) after the boot and at each app launch (best effort).
RUN=$1; CONF=$2; REPS=${3:-2}
export ROOT=${ROOT:-private}
. /root/work/flnight/fl-env.sh
W=/root/work/flnight
: > $DEVDIR/simfb.env
for kv in $CONF; do echo "$kv" >> $DEVDIR/simfb.env; done
echo "== $RUN: simfb.env: $(tr '\n' ' ' < $DEVDIR/simfb.env) ROOT=$ROOT OS=$OS MODE=$MODE PRIO=${PRIO:-none} EXTRA_ENV=${EXTRA_ENV:-}"
$W/fl-boot.sh
grep -a "simfb: SIMFB_\|present trace" $DEVDIR/data/var/log/*backboardd* 2>/dev/null | tail -5
TR=/run/user/0/x86sim-a64-orchard-fl-$OS-simfb.ring.trace
rm -f $W/trace-$RUN.bin
python3 $W/tracedump.py $TR $W/trace-$RUN.bin &
TDP=$!
PP=""
if [ -n "${PRIO:-}" ]; then
  $W/prio.sh orchard-fl-$OS $PRIO metalhostd
  ( while sleep 2; do $W/prio.sh orchard-fl-$OS $PRIO metalhostd Fluidity.app/Fluidity >/dev/null 2>&1; done ) &
  PP=$!
fi
$W/fl-bench.sh $RUN $REPS fluidity
kill $TDP $PP 2>/dev/null
sleep 1
cp $RUNDIR/mtlvk.log $W/mtlvk-$RUN.log 2>/dev/null; grep -a "simfb" $DEVDIR/data/var/log/com.apple.backboardd.log > $W/simfb-$RUN.log 2>/dev/null
python3 $W/fltab.py $RUN
python3 $W/tracewin.py $RUN $W/trace-$RUN.bin 2>&1 | tail -60
