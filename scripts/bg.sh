#!/usr/bin/env bash
# Run a command fully detached inside WSL/Linux, logging to a file.
#   scripts/bg.sh LOGFILE CMD...
log=$1; shift
setsid nohup bash -c '"$@"; echo "EXIT=$?"' _ "$@" > "$log" 2>&1 < /dev/null &
echo "started pid $! -> $log"
