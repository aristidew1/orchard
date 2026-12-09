#!/bin/bash
# encode.sh OUTDIR KEYINT: VieLift's welcome videos (orig/intro.mp4, orig/loop.mp4, copies of the checkout's
# app/src/main/assets/welcome) re-encoded with 8 slices per frame, everything else as shipped: x264 with the
# originals' settings (read from their SEI), CRF 19 (sizes within +3..+7 % of the originals), High@4.2 as labelled,
# full-range yuvj420p, BT.601 matrix, the same frame count and timestamps, the audio copied, the same container
# durations (mp4dur.py) and moov first.
set -euo pipefail
cd "$(dirname "$0")"; O=$1; K=$2; mkdir -p $O
X="subme=8:trellis=2:ref=3:me=hex:rc-lookahead=50:direct=auto:bframes=3:b-pyramid=normal:weightp=2:min-keyint=36:scenecut=40:slices=8:keyint=$K"
for v in intro loop; do
  ts=1000; [ $v = intro ] && ts=48000          # the originals' movie timescales
  ffmpeg -nostdin -v error -y -i orig/$v.mp4 -map 0 -c:a copy -c:v libx264 -preset medium -crf 19 -level 4.2 -x264-params "$X" \
    -pix_fmt yuvj420p -color_range pc -colorspace bt470bg -fps_mode passthrough -video_track_timescale 15360 \
    -movie_timescale $ts -movflags +faststart $O/$v.mp4
  python3 mp4dur.py orig/$v.mp4 $O/$v.mp4 --write > /dev/null
done
