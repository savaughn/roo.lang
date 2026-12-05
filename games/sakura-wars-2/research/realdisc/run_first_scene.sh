#!/bin/zsh
# usage: run.sh OUTDIR SECONDS PACK [extra ssrun args...]; first-scene inputs for disc 1
out=$1; secs=$2; pack=$3; shift 3
mkdir -p $out && cd $out || exit 1
P=(); for t in 30 34 38 42 46 50 54 58 62; do P+=(--press "${t}:start:0.2"); done
IMG=$(ls build/sakura-wars-2/disc1/*.cue)
/path/to/saroo-macos/emu/mednafen/ssrun --backend saroo --fast \
  --bios-jp /path/to/bios/sega_101.bin --cue "$IMG" --pack $pack --out . \
  --seconds $secs "${P[@]}" "$@" > ssrun.out 2>&1
tail -2 ssrun.out
