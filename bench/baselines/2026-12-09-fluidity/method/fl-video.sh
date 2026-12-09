#!/bin/bash
# fl-video.sh TAG "SIMFB_K=V ..." : boot this work's phone (fl-env.sh) with the given simfb.env, renice its display
# path (PRIO, default -5), keep the present trace and the host's memory-stall counters, play the numbered video
# (vidplay.sh) twice and measure AVAssetReader's decode speed.
TAG=$1; CONF=$2
. /root/work/flnight/fl-env.sh
W=/root/work/flnight
: > $DEVDIR/simfb.env
for kv in $CONF; do echo "$kv" >> $DEVDIR/simfb.env; done
echo "== $TAG: simfb.env: $(tr '\n' ' ' < $DEVDIR/simfb.env) ROOT=$ROOT OS=$OS PRIO=${PRIO:--5}"
$W/fl-boot.sh
[ "${PRIO:--5}" != none ] && $W/prio.sh orchard-fl-$OS ${PRIO:--5} metalhostd
rm -f $W/trace-$TAG.bin $W/mem-$TAG.jsonl
python3 $W/tracedump.py /run/user/0/x86sim-a64-orchard-fl-$OS-simfb.ring.trace $W/trace-$TAG.bin &
TD=$!
python3 $W/memlog.py $W/mem-$TAG.jsonl 900 &
ML=$!
( while sleep 2; do [ "${PRIO:--5}" != none ] && $W/prio.sh orchard-fl-$OS ${PRIO:--5} metalhostd AVRepro.app/AVRepro >/dev/null 2>&1; done ) &
PP=$!
$W/vidplay.sh $TAG 2
kill $TD $ML $PP 2>/dev/null
echo "video done $(date -Is)"
