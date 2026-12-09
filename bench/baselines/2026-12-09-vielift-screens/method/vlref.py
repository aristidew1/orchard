#!/usr/bin/env python3
"""vlref.py OUT.json [ROUNDS]: the same gestures and the same measurement as vlscreens.py, in Apple's Settings app on
the same phone: the simulator's own ceiling for a real app's scroll and push, to read VieLift's numbers against."""
import json
import sys
import time

import vlscreens as v


def main():
    out = sys.argv[1]
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    results = []
    v.x("launch", "--terminate-running-process", "com.apple.Preferences")
    time.sleep(4)
    for rnd in range(1, rounds + 1):
        print(f"== round {rnd} {time.strftime('%H:%M:%S')} load {open('/proc/loadavg').read().split()[0]}", flush=True)
        for _ in range(2):   # back to the root list
            b = v.ref(r'button "(Back|Settings)"')
            if not b:
                break
            try:
                v.tap_ref(b)
            except RuntimeError:
                pass
            time.sleep(1.2)
        v.scroll_pair("apple settings", results, rnd)
        g = v.ref(r'"General"')
        if g:
            v.run("apple settings push General", results, rnd, lambda: v.measure("apple settings push General", lambda: v.tap_ref(g)))
            b = v.ref(r'button "(Back|Settings)"')
            if b:
                v.run("apple settings pop", results, rnd, lambda: v.measure("apple settings pop", lambda: v.tap_ref(b)))
        time.sleep(1.0)
    summ = v.summary(results)
    print("== summary")
    for s in summ:
        print("  " + " ".join(f"{k}={val}" for k, val in s.items()))
    json.dump({"phone": v.P, "app": "com.apple.Preferences", "results": results, "summary": summ}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
