#!/bin/zsh
# walk.sh OUTNAME NUMBER...: random walks, one after the other; opened again as often as the app was closed
W=${0:A:h}; O="/Volumes/Macintosh HD$W/$1"; shift; cd /
for n in $*; do
  t=x_walk_$n; f="$O/$t.txt"; R="$O/$t"
  [[ -e $R ]] && { echo "$t: there already"; continue }
  BIN="$O/bin" nice -n 5 zsh $W/scripts/run.sh "$O" $t > "$f" 2>&1
  k=0
  while grep -q '"go":true' "$R/walk.json" 2>/dev/null && (( k++ < 8 )); do
    BIN="$O/bin" nice -n 5 zsh $W/scripts/run.sh "$O" $t again >> "$f" 2>&1
  done
  echo "$t: $(grep -c 'WRONG' "$f") wrong, $(grep -c '^-- ' "$f") steps, $(tail -1 "$f")"
done
