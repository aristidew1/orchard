#!/bin/bash
# bench/viewer: what a page drew against the phone's own pixels: canvas.png (read back from the page) vs ref.png (x86sim
# screenshot, full size) reduced to the canvas's size with an area filter (the ideal picture at that size).
#   cmp.sh CANVAS.png REF.png   -> SSIM all / Y, PSNR, and SSIM of the top third (status bar, labels: text)
C=$1; R=$2
IFS=, read W H < <(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$C")
m() { ffmpeg -v info -i "$C" -i "$R" -lavfi "$1" -f null - 2>&1 | grep -oE "$2" | head -1; }
ss=$(m "[1:v]scale=$W:$H:flags=area,format=rgb24[r];[0:v]format=rgb24[c];[c][r]ssim" "All:[0-9.]+")
ps=$(m "[1:v]scale=$W:$H:flags=area,format=rgb24[r];[0:v]format=rgb24[c];[c][r]psnr" "average:[0-9.]+")
top=$(m "[1:v]scale=$W:$H:flags=area,format=rgb24,crop=$W:$((H/3)):0:0[r];[0:v]format=rgb24,crop=$W:$((H/3)):0:0[c];[c][r]ssim" "All:[0-9.]+")
echo "{\"canvas\":\"${W}x$H\",\"ssim\":\"${ss#All:}\",\"psnr\":\"${ps#average:}\",\"ssim_top_third\":\"${top#All:}\"}"
