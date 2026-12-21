#!/bin/zsh
# decode again; count stderr lines that are NOT the null-muxer "non monotonically increasing dts" note
for f in "$@"; do
  t0=$(date +%s)
  all=$(/opt/homebrew/bin/ffmpeg -v error -nostdin -i "$f" -map '0:v:0?' -map '0:a?' -f null - 2>&1)
  n_all=$(printf '%s\n' "$all" | grep -c .)
  other=$(printf '%s\n' "$all" | grep . | grep -vc 'non monotonically increasing dts to muxer')
  printf '%s\tall_lines=%s\tother_than_dts=%s\t%ss\n' "$f" "$n_all" "$other" $(( $(date +%s) - t0 ))
  printf '%s\n' "$all" | grep . | grep -v 'non monotonically increasing dts to muxer' | head -n 3 | sed 's/^/   /'
done
echo finished
