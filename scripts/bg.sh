#!/usr/bin/env bash
# Run a command fully detached inside WSL/Linux, logging to a file.
#   scripts/bg.sh LOGFILE CMD...
# Under WSL a process started from a wsl.exe invocation that returns immediately can be reaped with it, so this
# waits a moment and checks that the job is still alive before returning.
log=$1; shift
setsid nohup bash -c '"$@"; echo "EXIT=$?"' _ "$@" > "$log" 2>&1 < /dev/null &
pid=$!
disown "$pid" 2>/dev/null || true
sleep 3
if kill -0 "$pid" 2>/dev/null || grep -q "^EXIT=" "$log"; then
  echo "started pid $pid -> $log"
else
  echo "job $pid died at start; log:" >&2; cat "$log" >&2; exit 1
fi
