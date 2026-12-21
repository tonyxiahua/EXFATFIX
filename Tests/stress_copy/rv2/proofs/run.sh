#!/bin/zsh
# run.sh BINARY OUTDIR JOBS SECS group/script …   runs proof scripts, each output goes to OUTDIR/<group>_<script>.txt
BIN=$1; OUT=$2; J=$3; L=$4; shift 4; mkdir -p $OUT; H=${0:A:h}
cat > $OUT/one.sh <<E2
#!/bin/zsh
cd /
n=\${1:gs,/,_,}
EXE=$BIN EXE_UNDER_TEST=$BIN /usr/bin/perl -e 'alarm shift; exec @ARGV' $L /usr/bin/python3 -I $H/\$1.py > $OUT/\$n.txt 2>&1
echo "rc \$?" >> $OUT/\$n.txt
E2
print -l $@ | xargs -P $J -n 1 zsh $OUT/one.sh
for f in $OUT/*.txt; do tail -1 $f | grep -q "rc 0" || echo "${f:t}: $(tail -1 $f)"; done
