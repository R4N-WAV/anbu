#!/bin/bash
# §3 grid: single tone T, and common-carrier probe (-36 dBFS probe + -12 dBFS 997 Hz carrier)
for pr in 0 40 60 80 90 95 100; do for f in 16 20 25 31.5 40 50 63 80 100 125 160 250 500 1000; do
  for lv in -36 -24 -12 -6; do ./sub_lab $f $lv $pr 0 tone; done
  ./sub_lab $f -36 $pr 0 carrier -12
  ./sub_lab $f -36 $pr 0 xcarrier -12
done; done
