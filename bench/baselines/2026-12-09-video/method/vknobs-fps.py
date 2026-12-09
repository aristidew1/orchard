"""vknobs-fps.py LOG: steady decode fps from a timestamped AVRepro decode log (lines '<epoch> AVREPRO decode fmt X
frame N pts ...', one every 30 frames), plus AVRepro's own whole-run figure and whether the translator settings
were applied."""
import re
import sys

text = open(sys.argv[1], errors="replace").read()
t = {}
for m in re.finditer(r"^(\d+\.\d+) AVREPRO decode fmt 0x34323066 frame (\d+) ", text, re.M):
    t[int(m.group(2))] = float(m.group(1))
tot = re.search(r"frames in ([0-9.]+)s = ([0-9.]+) fps", text)
steady = (480 - 90) / (t[480] - t[90]) if 90 in t and 480 in t and t[480] > t[90] else 0.0
gaps = [round(t[k + 30] - t[k], 2) for k in sorted(t) if k + 30 in t][:5]
conf = "conf" if re.search(r"translator\.conf|LIVE_ONLY|live only", text) else "no-conf-line"
print(f"steady {steady:.1f} fps; whole {tot.group(2) if tot else '?'} fps; gaps {gaps}; {conf}")
