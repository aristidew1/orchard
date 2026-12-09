"""tracedump.py TRACE OUT.bin: appends the patched simfb's present trace records (64 bytes each, simtrace.py's layout)
to OUT.bin every 5 s until killed, so a whole benchmark run's presents are kept (the trace holds 8192)."""
import os
import struct
import sys
import time

path, out = sys.argv[1], sys.argv[2]
done = None
while True:
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        time.sleep(5)
        continue
    if len(data) < 64:
        time.sleep(5)
        continue
    nrec, recsize = struct.unpack_from("<II", data, 8)
    n = struct.unpack_from("<Q", data, 16)[0]
    if done is None or n < done:
        done = max(0, n - nrec)
    lo = max(done, n - nrec)
    if n > lo:
        with open(out, "ab") as o:
            for i in range(lo, n):
                off = 64 + (i % nrec) * recsize
                o.write(data[off:off + recsize])
        done = n
    time.sleep(5)
