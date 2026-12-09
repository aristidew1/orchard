#!/bin/bash
# fl-bench.sh RUN_ID REPEATS APPS... : orchard's benchmark on this work's phone (fl-env.sh: OS, MODE, ROOT), apps built
# on Linux with Apple's SDK in this work's own scratch. The phone must already be up in the wanted mode (fl-boot.sh):
# the backend uses a phone already at its home screen as it is.
RUN=$1; REPS=$2; shift 2
. /root/work/flnight/fl-env.sh
cd /mnt/c/Users/arist/Dev/dev_ios/orchard
. scripts/env.sh >/dev/null 2>&1
export ORCHARD_X86SIM=$X ORCHARD_X86SIM_PHONE=$P
export ORCHARD_X86SIM_METAL=/root/audit/x86sim/build/linux-metal.sh
export X86SIM_SCRATCH=/root/work/metal-scratch
export ORCHARD_SCRATCH=/root/work/flnight/scratch
export ORCHARD_CALIBRATE_SWIFTC=/opt/swift-6.3.3/usr/bin/swiftc
export PYTHONUNBUFFERED=1
mkdir -p $ORCHARD_SCRATCH
echo "start $(date -Is) load $(cut -d' ' -f1-3 /proc/loadavg) OS=$OS MODE=$MODE ROOT=$ROOT phone=$P"
$X --phone $P gpu 2>&1 | tail -1
ios bench run --backend x86sim --os $OS --apps "$@" --repeats $REPS --no-compile-probes --run-id $RUN --out bench/results/$RUN
echo "bench exit=$? $(date -Is) load $(cut -d' ' -f1-3 /proc/loadavg)"
$X --phone $P gpu 2>&1 | tail -1
